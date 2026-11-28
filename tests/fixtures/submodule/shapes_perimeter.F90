!< The perimeter of the shapes.
submodule (shapes:shapes_area) shapes_perimeter
!< The perimeter of the shapes, a child of [[shapes_area]].
implicit none

contains
  module procedure perimeter
  p = 2.0 * pi * self%radius
  endprocedure perimeter
endsubmodule shapes_perimeter
