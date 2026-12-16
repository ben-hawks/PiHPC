/*
 * stream.c - a small STREAM-style memory bandwidth benchmark (OpenMP).
 *
 * Measures sustained memory bandwidth with four simple vector kernels:
 *   Copy  c = a          Scale b = s*c
 *   Add   c = a + b      Triad a = b + s*c
 * Arrays are much larger than the CPU caches, so the speed is limited by DRAM,
 * not by arithmetic. This is a fresh implementation in the spirit of John
 * McCalpin's STREAM (https://www.cs.virginia.edu/stream/); numbers from it are
 * NOT official STREAM results.
 *
 * usage: stream [elements_per_array] [repetitions]
 * Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
 */
#include <float.h>
#include <math.h>
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char **argv)
{
    long n = argc > 1 ? atol(argv[1]) : 4000000;   /* 3 arrays x 4M x 8 B = 96 MB */
    int reps = argc > 2 ? atoi(argv[2]) : 10;
    double *a = malloc(n * sizeof *a), *b = malloc(n * sizeof *b), *c = malloc(n * sizeof *c);
    if (!a || !b || !c) { fprintf(stderr, "out of memory for n=%ld\n", n); return 1; }
    const double s = 3.0;

    /* first touch in parallel so pages are placed by the threads that use them */
#pragma omp parallel for schedule(static)
    for (long i = 0; i < n; i++) { a[i] = 1.0; b[i] = 2.0; c[i] = 0.0; }

    const char *name[4] = {"Copy", "Scale", "Add", "Triad"};
    const double bytes[4] = {2.0 * 8 * n, 2.0 * 8 * n, 3.0 * 8 * n, 3.0 * 8 * n};
    double best[4] = {DBL_MAX, DBL_MAX, DBL_MAX, DBL_MAX}, avg[4] = {0};

    for (int k = 0; k < reps; k++) {
        double t[4];
        t[0] = omp_get_wtime();
#pragma omp parallel for schedule(static)
        for (long i = 0; i < n; i++) c[i] = a[i];
        t[0] = omp_get_wtime() - t[0];
        t[1] = omp_get_wtime();
#pragma omp parallel for schedule(static)
        for (long i = 0; i < n; i++) b[i] = s * c[i];
        t[1] = omp_get_wtime() - t[1];
        t[2] = omp_get_wtime();
#pragma omp parallel for schedule(static)
        for (long i = 0; i < n; i++) c[i] = a[i] + b[i];
        t[2] = omp_get_wtime() - t[2];
        t[3] = omp_get_wtime();
#pragma omp parallel for schedule(static)
        for (long i = 0; i < n; i++) a[i] = b[i] + s * c[i];
        t[3] = omp_get_wtime() - t[3];
        if (k == 0) continue;                       /* first pass is warm-up */
        for (int j = 0; j < 4; j++) { avg[j] += t[j]; if (t[j] < best[j]) best[j] = t[j]; }
    }

    /* verify: replay the recurrence on scalars */
    double ea = 1.0, eb = 2.0, ec = 0.0;
    for (int k = 0; k < reps; k++) { ec = ea; eb = s * ec; ec = ea + eb; ea = eb + s * ec; }
    double err = 0;
    for (long i = 0; i < n; i++) err += fabs(a[i] - ea) + fabs(b[i] - eb) + fabs(c[i] - ec);
    err /= 3.0 * n * fabs(ea);

    printf("threads=%d elements=%ld (%.1f MB total) reps=%d\n", omp_get_max_threads(), n,
           3.0 * 8 * n / 1e6, reps);
    printf("%-6s %12s %12s %12s\n", "Kernel", "Best MB/s", "Avg time", "Min time");
    for (int j = 0; j < 4; j++)
        printf("%-6s %12.1f %12.6f %12.6f\n", name[j], bytes[j] / best[j] / 1e6,
               avg[j] / (reps - 1), best[j]);
    printf("RESULT threads=%d triad_MBps=%.1f\n", omp_get_max_threads(), bytes[3] / best[3] / 1e6);
    printf("%s (relative error %.1e)\n", err < 1e-13 ? "VALIDATION OK" : "VALIDATION FAILED", err);
    free(a); free(b); free(c);
    return 0;
}
