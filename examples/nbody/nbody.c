/*
 * nbody.c - gravitational N-body simulation of a star cluster (MPI + OpenMP).
 *
 * N stars start in a Plummer sphere, the classic model of a globular cluster,
 * in "N-body units" (G = 1, total mass M = 1, total energy E = -1/4). Every star
 * feels the gravity of every other star (direct summation, O(N^2) work per step),
 * softened by a small length eps so close encounters stay finite. Time
 * integration uses the leapfrog (kick-drift-kick) scheme, which conserves energy
 * well over long times - the run checks it.
 *
 * Parallelisation: each rank owns N/P stars. Every step the ranks share all
 * positions with MPI_Allgatherv, then each rank computes the forces on its own
 * stars, with OpenMP threads splitting that loop.
 *
 * usage: nbody [N] [steps] [dt] [snapshot.csv]     (defaults 2048 200 0.01 -)
 * Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
 */
#include <math.h>
#include <mpi.h>
#include <omp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static const double EPS2 = 0.05 * 0.05; /* softening length squared */

static uint64_t rng = 88172645463325252ULL;
static double uniform(void) /* xorshift64*, deterministic so every rank builds the same cluster */
{
    rng ^= rng >> 12; rng ^= rng << 25; rng ^= rng >> 27;
    return ((rng * 2685821657736338717ULL) >> 11) * (1.0 / 9007199254740992.0);
}

/* Plummer sphere (Aarseth, Henon & Wielen 1974), scaled to N-body units */
static void plummer(int n, double *pos, double *vel)
{
    const double rs = 3 * M_PI / 16, vs = 1 / sqrt(rs);
    for (int i = 0; i < n; i++) {
        double r;
        do r = 1.0 / sqrt(pow(uniform(), -2.0 / 3.0) - 1.0); while (r > 20); /* trim rare outliers */
        double q, gq;
        do { q = uniform(); gq = 0.1 * uniform(); } while (gq > q * q * pow(1 - q * q, 3.5));
        double v = q * sqrt(2.0) * pow(1 + r * r, -0.25);
        for (int k = 0; k < 2; k++) {
            double *x = k ? &vel[3 * i] : &pos[3 * i], s = k ? v * vs : r * rs;
            double ct = 2 * uniform() - 1, st = sqrt(1 - ct * ct), ph = 2 * M_PI * uniform();
            x[0] = s * st * cos(ph); x[1] = s * st * sin(ph); x[2] = s * ct;
        }
    }
    /* move to the centre-of-mass frame */
    double cp[3] = {0}, cv[3] = {0};
    for (int i = 0; i < n; i++)
        for (int k = 0; k < 3; k++) { cp[k] += pos[3 * i + k] / n; cv[k] += vel[3 * i + k] / n; }
    for (int i = 0; i < n; i++)
        for (int k = 0; k < 3; k++) { pos[3 * i + k] -= cp[k]; vel[3 * i + k] -= cv[k]; }
}

/* accelerations (and optionally potential energy) of my stars [lo, lo+nl) from all n stars */
static double forces(int n, int lo, int nl, const double *pos, double *acc, double m)
{
    double epot = 0;
#pragma omp parallel for schedule(static) reduction(+ : epot)
    for (int i = lo; i < lo + nl; i++) {
        double ax = 0, ay = 0, az = 0, xi = pos[3 * i], yi = pos[3 * i + 1], zi = pos[3 * i + 2];
        for (int j = 0; j < n; j++) {
            double dx = pos[3 * j] - xi, dy = pos[3 * j + 1] - yi, dz = pos[3 * j + 2] - zi;
            double r2 = dx * dx + dy * dy + dz * dz + EPS2;
            double inv = 1.0 / sqrt(r2), inv3 = inv * inv * inv;
            ax += dx * inv3; ay += dy * inv3; az += dz * inv3;
            if (j != i) epot -= 0.5 * m * m * inv;  /* 1/2: each pair is seen twice */
        }
        double *a = &acc[3 * (i - lo)];
        a[0] = m * ax; a[1] = m * ay; a[2] = m * az;   /* self term adds 0 (dx = 0) */
    }
    return epot;
}

int main(int argc, char **argv)
{
    int provided, rank, size;
    MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &provided);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    int n = argc > 1 ? atoi(argv[1]) : 2048;
    int steps = argc > 2 ? atoi(argv[2]) : 200;
    double dt = argc > 3 ? atof(argv[3]) : 0.01;
    const char *snap = argc > 4 ? argv[4] : NULL;
    double m = 1.0 / n;

    /* who owns which stars */
    int *cnt = malloc(size * sizeof(int)), *dsp = malloc(size * sizeof(int));
    for (int r = 0, off = 0; r < size; r++) {
        int nl = n / size + (r < n % size);
        cnt[r] = 3 * nl; dsp[r] = 3 * off; off += nl;
    }
    int nl = cnt[rank] / 3, lo = dsp[rank] / 3;

    double *pos = malloc(3 * sizeof(double) * n), *vel = malloc(3 * sizeof(double) * n);
    double *acc = malloc(3 * sizeof(double) * (nl ? nl : 1));
    plummer(n, pos, vel); /* every rank builds the same cluster; each keeps vel[lo..] */
    double *myv = vel + 3 * lo, *myp = pos + 3 * lo;

    double ep = forces(n, lo, nl, pos, acc, m), ek = 0;
    for (int i = 0; i < 3 * nl; i++) ek += 0.5 * m * myv[i] * myv[i];
    double e[2] = {ek, ep}, e0[2];
    MPI_Allreduce(e, e0, 2, MPI_DOUBLE, MPI_SUM, MPI_COMM_WORLD);
    double E0 = e0[0] + e0[1];
    if (rank == 0) {
        printf("nbody: N=%d steps=%d dt=%g ranks=%d threads/rank=%d\n", n, steps, dt, size,
               omp_get_max_threads());
        printf("%6s %8s %12s %12s %12s %12s\n", "step", "time", "kinetic", "potential", "total",
               "virial 2K/|W|");
        printf("%6d %8.3f %12.6f %12.6f %12.6f %12.4f\n", 0, 0.0, e0[0], e0[1], E0, 2 * e0[0] / -e0[1]);
    }

    double t0 = MPI_Wtime(), tcomm = 0;
    int every = steps >= 10 ? steps / 10 : 1;
    double ekin = e0[0], epot = e0[1];
    for (int s = 1; s <= steps; s++) {
        for (int i = 0; i < 3 * nl; i++) { myv[i] += 0.5 * dt * acc[i]; myp[i] += dt * myv[i]; }
        double tc = MPI_Wtime();
        MPI_Allgatherv(MPI_IN_PLACE, 0, MPI_DATATYPE_NULL, pos, cnt, dsp, MPI_DOUBLE, MPI_COMM_WORLD);
        tcomm += MPI_Wtime() - tc;
        ep = forces(n, lo, nl, pos, acc, m);
        ek = 0;
        for (int i = 0; i < 3 * nl; i++) { myv[i] += 0.5 * dt * acc[i]; ek += 0.5 * m * myv[i] * myv[i]; }
        if (s % every == 0 || s == steps) {
            double el[2] = {ek, ep}, eg[2];
            MPI_Allreduce(el, eg, 2, MPI_DOUBLE, MPI_SUM, MPI_COMM_WORLD);
            ekin = eg[0]; epot = eg[1];
            if (rank == 0)
                printf("%6d %8.3f %12.6f %12.6f %12.6f %12.4f\n", s, s * dt, ekin, epot, ekin + epot,
                       2 * ekin / -epot);
        }
    }
    double t = MPI_Wtime() - t0;
    double inter = (double)n * n * steps;
    if (rank == 0) {
        printf("RESULT N=%d ranks=%d threads=%d steps=%d time=%.3f comm=%.3f "
               "interactions/s=%.3e energy_error=%.3e\n", n, size, omp_get_max_threads(), steps, t,
               tcomm, inter / t, fabs((ekin + epot - E0) / E0));
    }
    if (snap) { /* gather velocities too and write a CSV snapshot */
        MPI_Allgatherv(MPI_IN_PLACE, 0, MPI_DATATYPE_NULL, vel, cnt, dsp, MPI_DOUBLE, MPI_COMM_WORLD);
        if (rank == 0) {
            FILE *f = fopen(snap, "w");
            fprintf(f, "x,y,z,vx,vy,vz\n");
            for (int i = 0; i < n; i++)
                fprintf(f, "%.6f,%.6f,%.6f,%.6f,%.6f,%.6f\n", pos[3 * i], pos[3 * i + 1], pos[3 * i + 2],
                        vel[3 * i], vel[3 * i + 1], vel[3 * i + 2]);
            fclose(f);
            printf("snapshot written to %s\n", snap);
        }
    }
    free(pos); free(vel); free(acc); free(cnt); free(dsp);
    MPI_Finalize();
    return 0;
}
