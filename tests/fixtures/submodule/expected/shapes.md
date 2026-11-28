---
title: shapes
outline: [2, 4]
---

# shapes

> Plane shapes whose procedures are implemented in submodules.

 The area is implemented in [shapes_area](/api/shapes_area), the perimeter in [shapes_perimeter](/api/shapes_perimeter).

**Source**: `src/shapes.F90`

**Submodules**: [shapes_area](/api/shapes_area)

## Contents

- [circle](#circle)
- [area](#area)
- [perimeter](#perimeter)

## Derived Types

### circle

A circle.

**Components**

| Name | Type | Attributes | Description |
|------|------|------------|-------------|
| `radius` | real |  | Radius. |

**Type-Bound Procedures**

| Name | Attributes | Description |
|------|------------|-------------|
| [`area`](/api/shapes#area) | pass(self) | Area of the circle. |
| [`perimeter`](/api/shapes#perimeter) | pass(self) | Perimeter of the circle. |

## Interfaces

### area

Area of the circle.

**Attributes**: module

**Returns**: `real`

```fortran
function area(self) result(a)
```

**Arguments**

| Name | Type | Intent | Attributes | Description |
|------|------|--------|------------|-------------|
| `self` | class([circle](/api/shapes#circle)) | in |  | The circle. |

**Implemented in**: [shapes_area](/api/shapes_area#area)

### perimeter

Perimeter of the circle.

**Attributes**: module

**Returns**: `real`

```fortran
function perimeter(self) result(p)
```

**Arguments**

| Name | Type | Intent | Attributes | Description |
|------|------|--------|------------|-------------|
| `self` | class([circle](/api/shapes#circle)) | in |  | The circle. |

**Implemented in**: [shapes_perimeter](/api/shapes_perimeter#perimeter)
