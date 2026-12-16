! swe.f90 - rotating shallow-water model (geostrophic adjustment), Fortran 2008 + MPI.
!
! The shallow-water equations describe a thin layer of fluid on a rotating planet
! and are the "hello world" of weather and ocean models. We solve the linearised
! equations on a doubly periodic f-plane:
!     du/dt = -g dh/dx + f v
!     dv/dt = -g dh/dy - f u
!     dh/dt = -H (du/dx + dv/dy)
! on an Arakawa C-grid with forward-backward time stepping. A Gaussian bump of
! water is released at rest: gravity waves radiate away and the Coriolis force
! leaves behind a rotating, geostrophically balanced eddy whose size is set by the
! Rossby radius of deformation  L_R = sqrt(g H) / f.
!
! Parallelisation: the domain is split into horizontal strips (in j, Fortran's
! contiguous second index); each step every rank swaps one halo row with its
! neighbours above and below (MPI_Sendrecv). Total mass is conserved to rounding
! error; total energy is (nearly) conserved - both are checked.
!
! usage: swe [nx] [days] [outfile]     (defaults: 512 2.0 swe_h.pgm)
! Written for Tiny Titan. License: MIT (see ../LICENSE-EXAMPLES).
program swe
  use mpi_f08
  implicit none
  integer, parameter :: dp = kind(1.0d0)
  real(dp), parameter :: g = 9.81_dp, depth = 100.0_dp, f0 = 1.0e-4_dp, L = 2.0e6_dp
  real(dp), allocatable :: u(:,:), v(:,:), h(:,:)
  integer :: nx, ny, nloc, j0, j1, rank, nranks, up, down, nsteps, step, i, j, ip, im, nout
  real(dp) :: dx, dt, days, x, y, r2, mass0, energy0, mass, energy, hmax, t0, t1, c
  character(len=256) :: arg, outfile
  integer :: rem

  call MPI_Init()
  call MPI_Comm_rank(MPI_COMM_WORLD, rank)
  call MPI_Comm_size(MPI_COMM_WORLD, nranks)

  nx = 512; days = 2.0_dp; outfile = 'swe_h.pgm'
  if (command_argument_count() >= 1) then
     call get_command_argument(1, arg); read(arg, *) nx
  end if
  if (command_argument_count() >= 2) then
     call get_command_argument(2, arg); read(arg, *) days
  end if
  if (command_argument_count() >= 3) call get_command_argument(3, outfile)
  ny = nx
  if (ny < nranks) then
     if (rank == 0) print *, 'need at least one row per rank'
     call MPI_Abort(MPI_COMM_WORLD, 1)
  end if

  ! block decomposition of rows j = 1..ny over the ranks
  nloc = ny / nranks; rem = mod(ny, nranks)
  j0 = rank * nloc + min(rank, rem) + 1
  if (rank < rem) nloc = nloc + 1
  j1 = j0 + nloc - 1
  up = mod(rank + 1, nranks); down = mod(rank - 1 + nranks, nranks)   ! periodic in y

  dx = L / nx
  c = sqrt(g * depth)                      ! gravity-wave speed
  dt = 0.35_dp * dx / c                    ! CFL-limited time step
  nsteps = nint(days * 86400.0_dp / dt)
  nout = max(1, nsteps / 10)

  ! one halo row below (j0-1) and above (j1+1)
  allocate(u(nx, j0-1:j1+1), v(nx, j0-1:j1+1), h(nx, j0-1:j1+1))
  u = 0; v = 0
  do j = j0, j1
     do i = 1, nx
        x = (i - 0.5_dp) * dx - L / 2; y = (j - 0.5_dp) * dx - L / 2
        r2 = x * x + y * y
        h(i, j) = 1.0_dp * exp(-r2 / (2 * (L / 20) ** 2))      ! 1 m high bump, sigma = 100 km
     end do
  end do
  call exchange(h); call exchange(u); call exchange(v)
  call diagnostics(mass0, energy0, hmax)
  if (rank == 0) then
     write(*, '(a,i0,a,i0,a,i0,a)') 'swe: grid ', nx, ' x ', ny, ' on ', nranks, ' ranks'
     write(*, '(a,f7.2,a,f6.1,a,i0,a,f6.1,a)') 'dx = ', dx / 1e3, ' km, dt = ', dt, ' s, ', nsteps, &
          ' steps, Rossby radius = ', c / f0 / 1e3, ' km'
     write(*, '(a8,a10,a22,a22,a12)') 'step', 'hours', 'mass', 'energy', 'max h [m]'
     write(*, '(i8,f10.2,2es22.13,f12.5)') 0, 0.0, mass0, energy0, hmax
  end if

  t0 = MPI_Wtime()
  do step = 1, nsteps
     ! continuity: h from the divergence of the old velocities
     do j = j0, j1
        do i = 1, nx
           ip = merge(1, i + 1, i == nx)
           h(i, j) = h(i, j) - dt * depth * ((u(ip, j) - u(i, j)) + (v(i, j+1) - v(i, j))) / dx
        end do
     end do
     call exchange(h)
     ! momentum (u at west faces, v at south faces) with the NEW h (forward-backward)
     do j = j0, j1
        do i = 1, nx
           im = merge(nx, i - 1, i == 1)
           u(i, j) = u(i, j) - dt * g * (h(i, j) - h(im, j)) / dx &
                + dt * f0 * 0.25_dp * (v(i, j) + v(i, j+1) + v(im, j) + v(im, j+1))
        end do
     end do
     call exchange(u)
     do j = j0, j1
        do i = 1, nx
           ip = merge(1, i + 1, i == nx)
           v(i, j) = v(i, j) - dt * g * (h(i, j) - h(i, j-1)) / dx &
                - dt * f0 * 0.25_dp * (u(i, j) + u(ip, j) + u(i, j-1) + u(ip, j-1))
        end do
     end do
     call exchange(v)
     if (mod(step, nout) == 0 .or. step == nsteps) then
        call diagnostics(mass, energy, hmax)
        if (rank == 0) write(*, '(i8,f10.2,2es22.13,f12.5)') step, step * dt / 3600, mass, energy, hmax
     end if
  end do
  t1 = MPI_Wtime()

  call diagnostics(mass, energy, hmax)
  call write_pgm(trim(outfile))
  if (rank == 0) then
     write(*, '(a,i0,a,i0,a,f9.3,a,es10.3,a,es10.3,a,f9.4)') 'RESULT nx=', nx, ' ranks=', nranks, &
          ' time=', t1 - t0, ' mass_drift=', abs(mass - mass0) / mass0, &
          ' energy_drift=', abs(energy - energy0) / energy0, ' max_h=', hmax
     print '(a,a)', 'final height field written to ', trim(outfile)
  end if
  call MPI_Finalize()

contains

  subroutine exchange(a)
    ! send my top row up / receive my bottom halo from below, and vice versa
    real(dp), intent(inout) :: a(nx, j0-1:j1+1)
    call MPI_Sendrecv(a(:, j1), nx, MPI_DOUBLE_PRECISION, up, 1, &
                      a(:, j0-1), nx, MPI_DOUBLE_PRECISION, down, 1, MPI_COMM_WORLD, MPI_STATUS_IGNORE)
    call MPI_Sendrecv(a(:, j0), nx, MPI_DOUBLE_PRECISION, down, 2, &
                      a(:, j1+1), nx, MPI_DOUBLE_PRECISION, up, 2, MPI_COMM_WORLD, MPI_STATUS_IGNORE)
  end subroutine exchange

  subroutine diagnostics(m, e, hm)
    real(dp), intent(out) :: m, e, hm
    real(dp) :: loc(2), glob(2), lmax
    loc(1) = sum(h(:, j0:j1)) * dx * dx                                   ! volume anomaly [m^3]
    loc(2) = 0.5_dp * sum(depth * (u(:, j0:j1)**2 + v(:, j0:j1)**2) + g * h(:, j0:j1)**2) * dx * dx
    lmax = maxval(h(:, j0:j1))
    call MPI_Allreduce(loc, glob, 2, MPI_DOUBLE_PRECISION, MPI_SUM, MPI_COMM_WORLD)
    call MPI_Allreduce(lmax, hm, 1, MPI_DOUBLE_PRECISION, MPI_MAX, MPI_COMM_WORLD)
    m = glob(1); e = glob(2)
  end subroutine diagnostics

  subroutine write_pgm(fname)
    ! gather the height field on rank 0 and write a greyscale image (white = high water)
    character(len=*), intent(in) :: fname
    real(dp), allocatable :: all(:,:)
    integer, allocatable :: counts(:), displs(:)
    character(len=1), allocatable :: px(:)
    character(len=64) :: hdr
    integer :: k, unit, n
    real(dp) :: lo, hi
    allocate(counts(nranks), displs(nranks))
    call MPI_Gather(nloc * nx, 1, MPI_INTEGER, counts, 1, MPI_INTEGER, 0, MPI_COMM_WORLD)
    if (rank == 0) then
       displs(1) = 0
       do k = 2, nranks
          displs(k) = displs(k-1) + counts(k-1)
       end do
       allocate(all(nx, ny))
    else
       allocate(all(1, 1))
    end if
    call MPI_Gatherv(h(:, j0:j1), nloc * nx, MPI_DOUBLE_PRECISION, all, counts, displs, &
                     MPI_DOUBLE_PRECISION, 0, MPI_COMM_WORLD)
    if (rank == 0) then
       lo = minval(all); hi = maxval(all)
       allocate(px(nx * ny))
       n = 0
       do j = ny, 1, -1                       ! image rows run top to bottom
          do i = 1, nx
             n = n + 1
             px(n) = achar(int(255 * (all(i, j) - lo) / max(hi - lo, 1e-30_dp)))
          end do
       end do
       write(hdr, '(a,i0,1x,i0,a)') 'P5'//achar(10), nx, ny, achar(10)//'255'//achar(10)
       open(newunit=unit, file=fname, access='stream', form='unformatted', status='replace')
       write(unit) trim(hdr), px
       close(unit)
    end if
  end subroutine write_pgm
end program swe
