!< Plane shapes whose procedures are implemented in submodules.
module shapes
!< Plane shapes whose procedures are implemented in submodules.
!<
!< The area is implemented in [[shapes_area]], the perimeter in [[shapes_perimeter]].
implicit none
private
public :: circle

type :: circle
  !< A circle.
  real :: radius = 1.0 !< Radius.
  contains
    procedure, pass(self) :: area
    procedure, pass(self) :: perimeter
endtype circle

interface
  module function area(self) result(a)
  !< Area of the circle.
  class(circle), intent(in) :: self !< The circle.
  real                      :: a    !< The area.
  endfunction area

  module function perimeter(self) result(p)
  !< Perimeter of the circle.
  class(circle), intent(in) :: self !< The circle.
  real                      :: p    !< The perimeter.
  endfunction perimeter
endinterface
endmodule shapes
