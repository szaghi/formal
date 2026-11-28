!< The area of the shapes.
submodule (shapes) shapes_area
!< The area of the shapes.
implicit none
real, parameter :: pi = 3.14159265 !< Pi.

contains
  module function area(self) result(a)
  !< Pi times the square of the radius, with [[square]].
  class(circle), intent(in) :: self !< The circle.
  real                      :: a    !< The area.

  a = pi * square(self%radius)
  endfunction area

  pure function square(x) result(y)
  !< The square of a number.
  real, intent(in) :: x !< The number.
  real             :: y !< Its square.

  y = x * x
  endfunction square
endsubmodule shapes_area
