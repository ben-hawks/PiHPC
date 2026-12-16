/*
 * heat2d.c - steady-state heat (Laplace) equation on a square plate.
 * Hybrid MPI + OpenMP, 2-D domain decomposition with halo exchange,
 * parallel checkpoint/restart with MPI-IO, and a PGM image of the result.
 *
 * The plate is N x N interior points. The top edge is held at T = 1, the other
 * three edges at T = 0. We relax the 5-point stencil
 *        T[i][j] = (T[i-1][j] + T[i+1][j] + T[i][j-1] + T[i][j+1]) / 4
 * with red-black successive over-relaxation (SOR) until the largest change in a
 * sweep is below a tolerance. Red-black ordering makes the answer identical for
 * any number of ranks or threads. By symmetry the exact discrete answer at the
 * centre of the plate is 1/4, which the run checks.
 *
 * usage: heat2d [-n N] [-t tol] [-m maxiter] [-c ckpt_every] [-f ckpt_file]
 *               [-s max_seconds] [-o image.pgm]
 *   N must be odd (so there is a centre point). Defaults: N=511 tol=1e-7.
 * Exit status: 0 = finished, 3 = stopped early (signal or -s limit) after
 * writing a checkpoint - run again to continue from it.
 *
 * Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
 */
#include <math.h>
#include <mpi.h>
#include <omp.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define MAGIC 0x54544845415432ULL /* "TTHEAT2" */
#define HDR 32                     /* checkpoint header bytes: magic, N, iter, spare */

static volatile sig_atomic_t stop_requested = 0;
static void on_signal(int sig) { (void)sig; stop_requested = 1; }

typedef struct {
    int N, nx, ny, x0, y0;          /* global size, local size, global offset */
    int up, down, left, right;      /* neighbour ranks (MPI_PROC_NULL at the edge) */
    MPI_Comm cart;
    MPI_Datatype col;               /* one column of the local array (strided) */
    double *u;                      /* (ny+2) x (nx+2) with a 1-cell halo */
} Grid;

#define U(g, i, j) ((g)->u[(size_t)(i) * ((g)->nx + 2) + (j)])

static void split(int n, int parts, int idx, int *len, int *off)
{
    *len = n / parts + (idx < n % parts);
    *off = idx * (n / parts) + (idx < n % parts ? idx : n % parts);
}

static void halo_exchange(Grid *g)
{
    int nx = g->nx, ny = g->ny;
    /* rows are contiguous; columns use the strided 'col' datatype */
    MPI_Sendrecv(&U(g, 1, 1), nx, MPI_DOUBLE, g->up, 0,
                 &U(g, ny + 1, 1), nx, MPI_DOUBLE, g->down, 0, g->cart, MPI_STATUS_IGNORE);
    MPI_Sendrecv(&U(g, ny, 1), nx, MPI_DOUBLE, g->down, 1,
                 &U(g, 0, 1), nx, MPI_DOUBLE, g->up, 1, g->cart, MPI_STATUS_IGNORE);
    MPI_Sendrecv(&U(g, 1, 1), 1, g->col, g->left, 2,
                 &U(g, 1, nx + 1), 1, g->col, g->right, 2, g->cart, MPI_STATUS_IGNORE);
    MPI_Sendrecv(&U(g, 1, nx), 1, g->col, g->right, 3,
                 &U(g, 1, 0), 1, g->col, g->left, 3, g->cart, MPI_STATUS_IGNORE);
}

/* one half-sweep over points of colour c; returns the largest change */
static double sweep(Grid *g, int c, double omega)
{
    double dmax = 0.0;
#pragma omp parallel for reduction(max : dmax) schedule(static)
    for (int i = 1; i <= g->ny; i++) {
        int gy = g->y0 + i - 1;
        int j0 = 1 + (((c - gy - g->x0) % 2) + 2) % 2;
        for (int j = j0; j <= g->nx; j += 2) {
            double nb = 0.25 * (U(g, i - 1, j) + U(g, i + 1, j) + U(g, i, j - 1) + U(g, i, j + 1));
            double d = omega * (nb - U(g, i, j));
            U(g, i, j) += d;
            if (fabs(d) > dmax) dmax = fabs(d);
        }
    }
    return dmax;
}

/* file view (global N x N) and memory layout (local interior inside the halo) */
static void make_types(Grid *g, MPI_Datatype base, int halo, MPI_Datatype *file, MPI_Datatype *mem)
{
    int gs[2] = {g->N, g->N}, ls[2] = {g->ny, g->nx}, st[2] = {g->y0, g->x0};
    MPI_Type_create_subarray(2, gs, ls, st, MPI_ORDER_C, base, file);
    MPI_Type_commit(file);
    int ms[2] = {g->ny + 2 * halo, g->nx + 2 * halo}, ml[2] = {halo, halo};
    MPI_Type_create_subarray(2, ms, ls, ml, MPI_ORDER_C, base, mem);
    MPI_Type_commit(mem);
}

static void write_checkpoint(Grid *g, const char *fname, int64_t iter)
{
    char tmp[4096];
    snprintf(tmp, sizeof tmp, "%s.tmp", fname);
    int rank;
    MPI_Comm_rank(g->cart, &rank);
    MPI_File fh;
    MPI_File_open(g->cart, tmp, MPI_MODE_CREATE | MPI_MODE_WRONLY, MPI_INFO_NULL, &fh);
    if (rank == 0) {
        int64_t hdr[4] = {(int64_t)MAGIC, g->N, iter, 0};
        MPI_File_write_at(fh, 0, hdr, 4, MPI_INT64_T, MPI_STATUS_IGNORE);
    }
    MPI_Datatype ft, mt;
    make_types(g, MPI_DOUBLE, 1, &ft, &mt);
    MPI_File_set_view(fh, HDR, MPI_DOUBLE, ft, "native", MPI_INFO_NULL);
    MPI_File_write_all(fh, g->u, 1, mt, MPI_STATUS_IGNORE);
    MPI_File_close(&fh);
    MPI_Type_free(&ft);
    MPI_Type_free(&mt);
    /* write to a temporary name and rename: a crash mid-write never destroys the old checkpoint */
    if (rank == 0 && rename(tmp, fname) != 0) perror("rename checkpoint");
    MPI_Barrier(g->cart);
}

/* returns the iteration stored in the checkpoint, or -1 if there is no usable one */
static int64_t read_checkpoint(Grid *g, const char *fname)
{
    int rank;
    MPI_Comm_rank(g->cart, &rank);
    int64_t hdr[4] = {0, 0, -1, 0};
    if (rank == 0) {
        FILE *f = fopen(fname, "rb");
        if (f) {
            if (fread(hdr, sizeof(int64_t), 4, f) != 4) hdr[0] = 0;
            fclose(f);
        }
    }
    MPI_Bcast(hdr, 4, MPI_INT64_T, 0, g->cart);
    if (hdr[0] != (int64_t)MAGIC) return -1;
    if (hdr[1] != g->N) {
        if (rank == 0) fprintf(stderr, "checkpoint %s is for N=%ld, not N=%d - ignoring it\n",
                               fname, (long)hdr[1], g->N);
        return -1;
    }
    MPI_File fh;
    MPI_File_open(g->cart, fname, MPI_MODE_RDONLY, MPI_INFO_NULL, &fh);
    MPI_Datatype ft, mt;
    make_types(g, MPI_DOUBLE, 1, &ft, &mt);
    MPI_File_set_view(fh, HDR, MPI_DOUBLE, ft, "native", MPI_INFO_NULL);
    MPI_File_read_all(fh, g->u, 1, mt, MPI_STATUS_IGNORE);
    MPI_File_close(&fh);
    MPI_Type_free(&ft);
    MPI_Type_free(&mt);
    return hdr[2];
}

/* greyscale PGM image, written collectively: rank 0 writes the header, everyone their block */
static void write_pgm(Grid *g, const char *fname)
{
    int rank;
    MPI_Comm_rank(g->cart, &rank);
    char hdr[64];
    int hl = snprintf(hdr, sizeof hdr, "P5\n%d %d\n255\n", g->N, g->N);
    unsigned char *px = malloc((size_t)g->nx * g->ny);
    for (int i = 0; i < g->ny; i++)
        for (int j = 0; j < g->nx; j++) {
            double v = sqrt(fmin(fmax(U(g, i + 1, j + 1), 0.0), 1.0)); /* sqrt: show the gradient */
            px[(size_t)i * g->nx + j] = (unsigned char)lrint(255 * v);
        }
    MPI_File fh;
    MPI_File_delete(fname, MPI_INFO_NULL); /* ignore error if absent */
    MPI_File_open(g->cart, fname, MPI_MODE_CREATE | MPI_MODE_WRONLY, MPI_INFO_NULL, &fh);
    if (rank == 0) MPI_File_write_at(fh, 0, hdr, hl, MPI_CHAR, MPI_STATUS_IGNORE);
    int gs[2] = {g->N, g->N}, ls[2] = {g->ny, g->nx}, st[2] = {g->y0, g->x0};
    MPI_Datatype ft;
    MPI_Type_create_subarray(2, gs, ls, st, MPI_ORDER_C, MPI_UNSIGNED_CHAR, &ft);
    MPI_Type_commit(&ft);
    MPI_File_set_view(fh, hl, MPI_UNSIGNED_CHAR, ft, "native", MPI_INFO_NULL);
    MPI_File_write_all(fh, px, g->nx * g->ny, MPI_UNSIGNED_CHAR, MPI_STATUS_IGNORE);
    MPI_File_close(&fh);
    MPI_Type_free(&ft);
    free(px);
}

int main(int argc, char **argv)
{
    int provided, rank, size;
    /* FUNNELED: only the main thread calls MPI; OpenMP threads just compute */
    MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &provided);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    int N = 511, maxiter = 200000, ckpt_every = 500;
    double tol = 1e-7, max_seconds = 0;
    const char *ckpt = "heat2d.ckpt", *image = "heat2d.pgm";
    int opt;
    while ((opt = getopt(argc, argv, "n:t:m:c:f:s:o:")) != -1) {
        switch (opt) {
        case 'n': N = atoi(optarg); break;
        case 't': tol = atof(optarg); break;
        case 'm': maxiter = atoi(optarg); break;
        case 'c': ckpt_every = atoi(optarg); break;
        case 'f': ckpt = optarg; break;
        case 's': max_seconds = atof(optarg); break;
        case 'o': image = optarg; break;
        default:
            if (rank == 0) fprintf(stderr, "bad option\n");
            MPI_Abort(MPI_COMM_WORLD, 1);
        }
    }
    if (N < 3 || N % 2 == 0) {
        if (rank == 0) fprintf(stderr, "N must be odd and >= 3\n");
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    signal(SIGUSR1, on_signal); /* Slurm --signal=... / srun forwards it to us */
    signal(SIGTERM, on_signal);

    Grid g = {.N = N};
    int dims[2] = {0, 0}, periods[2] = {0, 0}, coords[2];
    MPI_Dims_create(size, 2, dims);
    MPI_Cart_create(MPI_COMM_WORLD, 2, dims, periods, 0, &g.cart);
    MPI_Cart_coords(g.cart, rank, 2, coords);
    MPI_Cart_shift(g.cart, 0, 1, &g.up, &g.down);
    MPI_Cart_shift(g.cart, 1, 1, &g.left, &g.right);
    split(N, dims[0], coords[0], &g.ny, &g.y0);
    split(N, dims[1], coords[1], &g.nx, &g.x0);
    g.u = calloc((size_t)(g.nx + 2) * (g.ny + 2), sizeof(double));
    MPI_Type_vector(g.ny, 1, g.nx + 2, MPI_DOUBLE, &g.col);
    MPI_Type_commit(&g.col);

    /* boundary: the top edge (halo row 0 of the top ranks) is hot */
    if (g.up == MPI_PROC_NULL)
        for (int j = 1; j <= g.nx; j++) U(&g, 0, j) = 1.0;

    int64_t iter = read_checkpoint(&g, ckpt);
    if (iter < 0) iter = 0;
    if (rank == 0) {
        printf("heat2d: N=%d ranks=%d (grid %dx%d) threads/rank=%d tol=%g\n", N, size, dims[0],
               dims[1], omp_get_max_threads(), tol);
        if (iter > 0) printf("RESTART from checkpoint %s at iteration %ld\n", ckpt, (long)iter);
        fflush(stdout);
    }
    halo_exchange(&g);

    double omega = 2.0 / (1.0 + sin(M_PI / (N + 1))); /* optimal SOR factor for this grid */
    double t0 = MPI_Wtime(), diff = 1.0;
    int64_t start_iter = iter;
    int status = 0; /* 0 running, 1 converged, 2 maxiter, 3 stopped early */
    while (!status) {
        double d0 = sweep(&g, 0, omega);
        halo_exchange(&g);
        double d1 = sweep(&g, 1, omega);
        halo_exchange(&g);
        double local = fmax(d0, d1);
        iter++;
        /* combine the convergence test and the "please stop" flag in one reduction */
        double in[2] = {local, (double)stop_requested}, out[2];
        if (max_seconds > 0 && MPI_Wtime() - t0 > max_seconds) in[1] = 1;
        MPI_Allreduce(in, out, 2, MPI_DOUBLE, MPI_MAX, g.cart);
        diff = out[0];
        if (diff < tol) status = 1;
        else if (iter >= maxiter) status = 2;
        else if (out[1] > 0) status = 3;
        if (rank == 0 && iter % 500 == 0) {
            printf("iter %8ld  max change %.3e\n", (long)iter, diff);
            fflush(stdout);
        }
        if (status == 3 || (ckpt_every > 0 && iter % ckpt_every == 0)) {
            write_checkpoint(&g, ckpt, iter);
            if (rank == 0 && status == 3) printf("CHECKPOINT written at iteration %ld\n", (long)iter);
        }
    }
    double t = MPI_Wtime() - t0;

    /* value at the centre of the plate (exact answer 0.25) */
    int c = (N - 1) / 2;
    double centre = -1.0, gc;
    if (c >= g.y0 && c < g.y0 + g.ny && c >= g.x0 && c < g.x0 + g.nx)
        centre = U(&g, c - g.y0 + 1, c - g.x0 + 1);
    MPI_Allreduce(&centre, &gc, 1, MPI_DOUBLE, MPI_MAX, g.cart);

    if (status != 3) write_pgm(&g, image);
    if (rank == 0) {
        double updates = (double)N * N * (iter - start_iter);
        printf("RESULT N=%d ranks=%d threads=%d iters=%ld time=%.3f Mupdates/s=%.1f centre=%.6f "
               "status=%s\n", N, size, omp_get_max_threads(), (long)iter, t, updates / t / 1e6, gc,
               status == 1 ? "converged" : status == 2 ? "maxiter" : "stopped");
        if (status != 3) printf("image written to %s\n", image);
    }
    MPI_Type_free(&g.col);
    free(g.u);
    MPI_Comm_free(&g.cart);
    MPI_Finalize();
    return status == 3 ? 3 : 0;
}
