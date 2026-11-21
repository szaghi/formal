!< A module whose procedure takes a dummy function declared by an interface block.
module dummy_procedure
!< A module whose procedure takes a dummy function declared by an interface block.
implicit none
private
public :: apply

contains
   subroutine apply(n, f)
   !< Call f on 1..n.
   integer, intent(in) :: n !< Count.
   interface
      function f(j) result(p)
      !< A function of j.
      integer, intent(in) :: j !< Argument.
      real                :: p !< Value.
      endfunction f
   endinterface
   integer :: j !< Counter.
   real    :: s !< Sum.

   s = 0.0
   do j = 1, n
      s = s + f(j)
   enddo
   endsubroutine apply
endmodule dummy_procedure
