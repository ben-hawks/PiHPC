/*
 * pi.c - Monte Carlo estimate of pi, used to measure strong and weak scaling.
 *
 * Throw random points into the unit square; the fraction that lands inside the
 * quarter circle x^2 + y^2 < 1 tends to pi/4. Each rank throws its own points
 * with an independent random stream, then one MPI_Reduce adds up the hits.
 *
 * usage: pi strong <total_samples>     (work fixed in total  -> strong scaling)
 *        pi weak   <samples_per_rank>  (work fixed per rank  -> weak scaling)
 *
 * Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
 */
#include <math.h>
#include <mpi.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* splitmix64: tiny, fast, good-quality generator; one independent stream per rank */
static inline uint64_t splitmix64(uint64_t *s)
{
    uint64_t z = (*s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

int main(int argc, char **argv)
{
    int rank, size;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    if (argc < 3 || (strcmp(argv[1], "strong") && strcmp(argv[1], "weak"))) {
        if (rank == 0) fprintf(stderr, "usage: %s strong|weak <samples>\n", argv[0]);
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    int weak = !strcmp(argv[1], "weak");
    long long n = atoll(argv[2]);
    long long total = weak ? n * size : n;
    /* split the total as evenly as possible */
    long long mine = total / size + (rank < total % size ? 1 : 0);

    MPI_Barrier(MPI_COMM_WORLD);
    double t0 = MPI_Wtime();

    uint64_t state = 0x1234567ULL + 0x9E3779B97F4A7C15ULL * (uint64_t)(rank + 1);
    long long hits = 0;
    const double scale = 1.0 / 9007199254740992.0; /* 2^-53 */
    for (long long i = 0; i < mine; i++) {
        double x = (splitmix64(&state) >> 11) * scale;
        double y = (splitmix64(&state) >> 11) * scale;
        hits += (x * x + y * y < 1.0);
    }

    long long total_hits = 0;
    MPI_Reduce(&hits, &total_hits, 1, MPI_LONG_LONG, MPI_SUM, 0, MPI_COMM_WORLD);
    double t = MPI_Wtime() - t0;

    if (rank == 0) {
        double pi = 4.0 * (double)total_hits / (double)total;
        double err = fabs(pi - M_PI);
        /* statistical 1-sigma error of the estimate: 4*sqrt(p(1-p)/N), p = pi/4 */
        double sigma = 4.0 * sqrt((M_PI / 4) * (1 - M_PI / 4) / (double)total);
        printf("pi ~= %.10f  |error| = %.2e  (expected ~%.1e)\n", pi, err, sigma);
        printf("RESULT mode=%s ranks=%d samples=%lld time=%.4f rate=%.3e\n",
               weak ? "weak" : "strong", size, total, t, (double)total / t);
        printf("%s\n", err < 6 * sigma ? "PI OK" : "PI FAILED");
    }
    MPI_Finalize();
    return 0;
}
