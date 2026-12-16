/*
 * pingpong.c - OSU-style point-to-point latency and bandwidth between rank 0 and rank 1.
 *
 * Rank 0 sends a message, rank 1 sends it straight back ("ping-pong").
 *   latency   = (round-trip time) / 2          - dominated by software + network setup
 *   bandwidth = message size / one-way time     - dominated by the link (100 Mb/s-1 Gb/s on a Pi)
 * Running it with both ranks on one node, then on two nodes, shows the difference between
 * shared-memory and Ethernet communication.
 *
 * usage: pingpong [max_bytes]          (default 4 MiB)
 * Written for Tiny Titan (inspired by the OSU Micro-Benchmarks osu_latency/osu_bw).
 * License: MIT (see ../LICENSE-EXAMPLES).
 */
#include <mpi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv)
{
    int rank, size;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    if (size < 2) {
        if (rank == 0) fprintf(stderr, "pingpong needs at least 2 ranks\n");
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    long maxb = argc > 1 ? atol(argv[1]) : 4L << 20;
    char *buf = malloc(maxb > 0 ? maxb : 1);
    memset(buf, rank, maxb > 0 ? maxb : 1);

    char me[MPI_MAX_PROCESSOR_NAME], peer[MPI_MAX_PROCESSOR_NAME];
    int len;
    MPI_Get_processor_name(me, &len);
    if (rank == 0) MPI_Recv(peer, sizeof peer, MPI_CHAR, 1, 9, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    if (rank == 1) MPI_Send(me, sizeof me, MPI_CHAR, 0, 9, MPI_COMM_WORLD);
    if (rank == 0) {
        printf("# rank 0 on %s, rank 1 on %s -> %s\n", me, peer,
               strcmp(me, peer) ? "INTER-node (network)" : "INTRA-node (shared memory)");
        printf("# %10s %14s %14s\n", "bytes", "latency[us]", "bandwidth[MB/s]");
    }

    int ok = 1;
    for (long nb = 0; nb <= maxb; nb = nb ? nb * 2 : 1) {
        /* fewer iterations for big messages so the run stays short */
        int iters = nb <= 8192 ? 1000 : nb <= 262144 ? 100 : 20, warm = iters / 10;
        double t0 = 0;
        for (int i = 0; i < iters + warm; i++) {
            if (i == warm) { MPI_Barrier(MPI_COMM_WORLD); t0 = MPI_Wtime(); }
            if (rank == 0) {
                MPI_Send(buf, nb, MPI_CHAR, 1, 1, MPI_COMM_WORLD);
                MPI_Recv(buf, nb, MPI_CHAR, 1, 1, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
            } else if (rank == 1) {
                MPI_Recv(buf, nb, MPI_CHAR, 0, 1, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
                MPI_Send(buf, nb, MPI_CHAR, 0, 1, MPI_COMM_WORLD);
            }
        }
        double oneway = (MPI_Wtime() - t0) / iters / 2.0;
        if (rank == 0) {
            printf("  %10ld %14.2f %14.2f\n", nb, oneway * 1e6, nb ? nb / oneway / 1e6 : 0.0);
            if (!(oneway > 0)) ok = 0;
        }
    }
    /* data integrity: one last round trip with a known byte pattern must come back unchanged */
    if (maxb > 0) {
        if (rank == 0) {
            for (long i = 0; i < maxb; i++) buf[i] = (char)(i * 7 + 3);
            MPI_Send(buf, maxb, MPI_CHAR, 1, 2, MPI_COMM_WORLD);
            memset(buf, 0, maxb);
            MPI_Recv(buf, maxb, MPI_CHAR, 1, 2, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
            for (long i = 0; i < maxb; i++) if (buf[i] != (char)(i * 7 + 3)) { ok = 0; break; }
        } else if (rank == 1) {
            MPI_Recv(buf, maxb, MPI_CHAR, 0, 2, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
            MPI_Send(buf, maxb, MPI_CHAR, 0, 2, MPI_COMM_WORLD);
        }
    }
    if (rank == 0) printf("%s\n", ok ? "PINGPONG OK" : "PINGPONG FAILED");
    free(buf);
    MPI_Finalize();
    return 0;
}
