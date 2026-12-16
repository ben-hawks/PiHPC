/*
 * hello.c - the "first job" on Tiny Titan.
 *
 * Every MPI rank reports where it is running (node, CPU core), then the
 * ranks do two classic communication patterns:
 *   1. a ring: a token is passed 0 -> 1 -> ... -> N-1 -> 0, each rank adds 1
 *   2. a collective: MPI_Allreduce sums the rank numbers on every rank
 * Both results are checked against the value we can compute by hand.
 *
 * Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
 */
#define _GNU_SOURCE
#include <mpi.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv)
{
    int rank, size, namelen;
    char node[MPI_MAX_PROCESSOR_NAME];

    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    MPI_Get_processor_name(node, &namelen);

    /* Gather one line per rank on rank 0 so the output is in rank order
     * (printf from many ranks at once interleaves unpredictably). */
    char line[256];
    snprintf(line, sizeof line, "Hello from rank %3d of %3d on %-12.64s (core %d)",
             rank, size, node, sched_getcpu());
    char *all = NULL;
    if (rank == 0) all = malloc((size_t)size * sizeof line);
    MPI_Gather(line, sizeof line, MPI_CHAR, all, sizeof line, MPI_CHAR, 0, MPI_COMM_WORLD);
    if (rank == 0) {
        for (int r = 0; r < size; r++) printf("%s\n", all + (size_t)r * sizeof line);
        free(all);
    }

    /* 1. Ring: rank 0 starts the token at 0; every rank adds 1 and passes it on. */
    int token = 0;
    int next = (rank + 1) % size, prev = (rank + size - 1) % size;
    double t0 = MPI_Wtime();
    if (rank == 0) {
        token = 1;
        MPI_Send(&token, 1, MPI_INT, next, 0, MPI_COMM_WORLD);
        MPI_Recv(&token, 1, MPI_INT, prev, 0, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    } else {
        MPI_Recv(&token, 1, MPI_INT, prev, 0, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        token += 1;
        MPI_Send(&token, 1, MPI_INT, next, 0, MPI_COMM_WORLD);
    }
    double tring = MPI_Wtime() - t0;

    /* 2. Collective: sum of 0..size-1 must equal size*(size-1)/2. */
    int sum = 0;
    MPI_Allreduce(&rank, &sum, 1, MPI_INT, MPI_SUM, MPI_COMM_WORLD);

    /* Count distinct nodes: compare names via a gather on rank 0. */
    char *names = NULL;
    if (rank == 0) names = calloc((size_t)size, MPI_MAX_PROCESSOR_NAME);
    MPI_Gather(node, MPI_MAX_PROCESSOR_NAME, MPI_CHAR, names, MPI_MAX_PROCESSOR_NAME,
               MPI_CHAR, 0, MPI_COMM_WORLD);

    if (rank == 0) {
        int nnodes = 0;
        for (int i = 0; i < size; i++) {
            int seen = 0;
            for (int j = 0; j < i; j++)
                if (!strcmp(names + (size_t)i * MPI_MAX_PROCESSOR_NAME,
                            names + (size_t)j * MPI_MAX_PROCESSOR_NAME)) { seen = 1; break; }
            nnodes += !seen;
        }
        free(names);
        printf("Ranks: %d on %d node(s)\n", size, nnodes);
        printf("Ring: token=%d expected=%d time=%.1f us -> %s\n", token, size,
               tring * 1e6, token == size ? "RING OK" : "RING FAILED");
        printf("Allreduce: sum=%d expected=%d -> %s\n", sum, size * (size - 1) / 2,
               sum == size * (size - 1) / 2 ? "ALLREDUCE OK" : "ALLREDUCE FAILED");
    }
    MPI_Finalize();
    return 0;
}
