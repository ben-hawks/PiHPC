/*
 * pio.c - three ways for many MPI ranks to write (and read back) one distributed array:
 *
 *   posix  : file-per-process. Every rank writes its own file. Simple and often fast,
 *            but N ranks make N files (painful at scale: metadata load, many tiny files).
 *   mpiio  : one shared file, written collectively with MPI-IO (MPI_File_write_at_all).
 *   hdf5   : one shared, self-describing HDF5 file (dataset + attributes) written
 *            collectively through HDF5's MPI-IO driver. Readable by h5dump, Python, ...
 *
 * Each rank owns `mb` MiB of doubles; element k of the global array holds the value k,
 * so the read-back check can verify every byte. Times and bandwidths are printed.
 *
 * usage: pio <directory> [MiB_per_rank] [repeats]
 * Build without HDF5: make NOHDF5=1
 * Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
 */
#include <errno.h>
#include <fcntl.h>
#include <mpi.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifndef NOHDF5
#include <hdf5.h>
#endif

static int rank, size;
static long long nloc, off;        /* local element count, global offset */
static double *buf;

static void fill(void) { for (long long i = 0; i < nloc; i++) buf[i] = (double)(off + i); }
static long long verify(void)
{
    long long bad = 0;
    for (long long i = 0; i < nloc; i++) bad += buf[i] != (double)(off + i);
    long long tot;
    MPI_Allreduce(&bad, &tot, 1, MPI_LONG_LONG, MPI_SUM, MPI_COMM_WORLD);
    return tot;
}

static void report(const char *method, const char *op, double t, long long bad)
{
    double tmax;
    MPI_Reduce(&t, &tmax, 1, MPI_DOUBLE, MPI_MAX, 0, MPI_COMM_WORLD);
    double mib = (double)nloc * size * sizeof(double) / (1 << 20);
    if (rank == 0)
        printf("RESULT method=%-5s op=%-5s ranks=%d size_MiB=%.0f time=%.3f MiBps=%.1f %s\n", method,
               op, size, mib, tmax, mib / tmax, bad < 0 ? "" : bad ? "VERIFY FAILED" : "VERIFY OK");
}

static void do_posix(const char *dir)
{
    char fn[4096];
    snprintf(fn, sizeof fn, "%s/posix.%05d.dat", dir, rank);
    fill();
    MPI_Barrier(MPI_COMM_WORLD);
    double t = MPI_Wtime();
    int fd = open(fn, O_CREAT | O_TRUNC | O_WRONLY, 0644);
    if (fd < 0) { perror(fn); MPI_Abort(MPI_COMM_WORLD, 1); }
    size_t want = nloc * sizeof(double), done = 0;
    while (done < want) {
        ssize_t w = write(fd, (char *)buf + done, want - done);
        if (w < 0) { perror("write"); MPI_Abort(MPI_COMM_WORLD, 1); }
        done += w;
    }
    fsync(fd);   /* make sure the data really left this node (NFS!) */
    close(fd);
    report("posix", "write", MPI_Wtime() - t, -1);

    memset(buf, 0, want);
    MPI_Barrier(MPI_COMM_WORLD);
    t = MPI_Wtime();
    fd = open(fn, O_RDONLY);
    done = 0;
    while (done < want) {
        ssize_t r = read(fd, (char *)buf + done, want - done);
        if (r <= 0) { perror("read"); MPI_Abort(MPI_COMM_WORLD, 1); }
        done += r;
    }
    close(fd);
    t = MPI_Wtime() - t;
    report("posix", "read", t, verify());
}

static void do_mpiio(const char *dir)
{
    char fn[4096];
    snprintf(fn, sizeof fn, "%s/shared.mpiio.dat", dir);
    fill();
    MPI_File fh;
    MPI_Barrier(MPI_COMM_WORLD);
    double t = MPI_Wtime();
    MPI_File_open(MPI_COMM_WORLD, fn, MPI_MODE_CREATE | MPI_MODE_WRONLY, MPI_INFO_NULL, &fh);
    MPI_File_set_size(fh, 0);
    /* every rank writes its block at its own byte offset - collectively ("_all") */
    MPI_File_write_at_all(fh, off * (MPI_Offset)sizeof(double), buf, (int)nloc, MPI_DOUBLE,
                          MPI_STATUS_IGNORE);
    MPI_File_sync(fh);
    MPI_File_close(&fh);
    report("mpiio", "write", MPI_Wtime() - t, -1);

    memset(buf, 0, nloc * sizeof(double));
    MPI_Barrier(MPI_COMM_WORLD);
    t = MPI_Wtime();
    MPI_File_open(MPI_COMM_WORLD, fn, MPI_MODE_RDONLY, MPI_INFO_NULL, &fh);
    MPI_File_read_at_all(fh, off * (MPI_Offset)sizeof(double), buf, (int)nloc, MPI_DOUBLE,
                         MPI_STATUS_IGNORE);
    MPI_File_close(&fh);
    t = MPI_Wtime() - t;
    report("mpiio", "read", t, verify());
}

#ifndef NOHDF5
static void do_hdf5(const char *dir)
{
    char fn[4096];
    snprintf(fn, sizeof fn, "%s/shared.h5", dir);
    fill();
    hsize_t gdim = (hsize_t)nloc * size, start = (hsize_t)off, count = (hsize_t)nloc;
    MPI_Barrier(MPI_COMM_WORLD);
    double t = MPI_Wtime();
    hid_t fapl = H5Pcreate(H5P_FILE_ACCESS);
    H5Pset_fapl_mpio(fapl, MPI_COMM_WORLD, MPI_INFO_NULL);   /* HDF5 on top of MPI-IO */
    hid_t f = H5Fcreate(fn, H5F_ACC_TRUNC, H5P_DEFAULT, fapl);
    hid_t fspace = H5Screate_simple(1, &gdim, NULL);
    hid_t dset = H5Dcreate2(f, "/values", H5T_NATIVE_DOUBLE, fspace, H5P_DEFAULT, H5P_DEFAULT,
                            H5P_DEFAULT);
    /* metadata: attributes describe the data (written by all ranks, same value) */
    hid_t aspace = H5Screate(H5S_SCALAR);
    hid_t attr = H5Acreate2(dset, "nranks", H5T_NATIVE_INT, aspace, H5P_DEFAULT, H5P_DEFAULT);
    H5Awrite(attr, H5T_NATIVE_INT, &size);
    H5Aclose(attr); H5Sclose(aspace);
    H5Sselect_hyperslab(fspace, H5S_SELECT_SET, &start, NULL, &count, NULL);
    hid_t mspace = H5Screate_simple(1, &count, NULL);
    hid_t xfer = H5Pcreate(H5P_DATASET_XFER);
    H5Pset_dxpl_mpio(xfer, H5FD_MPIO_COLLECTIVE);
    H5Dwrite(dset, H5T_NATIVE_DOUBLE, mspace, fspace, xfer, buf);
    H5Dclose(dset); H5Sclose(fspace); H5Sclose(mspace); H5Fclose(f);
    report("hdf5", "write", MPI_Wtime() - t, -1);

    memset(buf, 0, nloc * sizeof(double));
    MPI_Barrier(MPI_COMM_WORLD);
    t = MPI_Wtime();
    f = H5Fopen(fn, H5F_ACC_RDONLY, fapl);
    dset = H5Dopen2(f, "/values", H5P_DEFAULT);
    fspace = H5Dget_space(dset);
    H5Sselect_hyperslab(fspace, H5S_SELECT_SET, &start, NULL, &count, NULL);
    mspace = H5Screate_simple(1, &count, NULL);
    H5Dread(dset, H5T_NATIVE_DOUBLE, mspace, fspace, xfer, buf);
    H5Dclose(dset); H5Sclose(fspace); H5Sclose(mspace); H5Fclose(f);
    t = MPI_Wtime() - t;
    report("hdf5", "read", t, verify());
    H5Pclose(xfer); H5Pclose(fapl);
}
#endif

int main(int argc, char **argv)
{
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);
    if (argc < 2) {
        if (rank == 0) fprintf(stderr, "usage: %s <dir> [MiB_per_rank] [repeats]\n", argv[0]);
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    const char *dir = argv[1];
    double mb = argc > 2 ? atof(argv[2]) : 8;
    int reps = argc > 3 ? atoi(argv[3]) : 1;
    nloc = (long long)(mb * (1 << 20) / sizeof(double));
    off = (long long)rank * nloc;
    buf = malloc(nloc * sizeof(double));
    if (rank == 0) {
        if (mkdir(dir, 0755) && errno != EEXIST) { perror(dir); MPI_Abort(MPI_COMM_WORLD, 1); }
        printf("pio: %d ranks x %.1f MiB = %.1f MiB per method, directory %s\n", size, mb, mb * size, dir);
    }
    MPI_Barrier(MPI_COMM_WORLD);
    for (int r = 0; r < reps; r++) {
        do_posix(dir);
        do_mpiio(dir);
#ifndef NOHDF5
        do_hdf5(dir);
#endif
    }
    if (rank == 0)
        printf("note: reads right after writes may come from the page cache (too fast to be true?)\n");
    free(buf);
    MPI_Finalize();
    return 0;
}
