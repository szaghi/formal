---
title: shapes_area
outline: [2, 4]
---

# shapes_area

> The area of the shapes.

**Source**: `src/shapes_area.F90`

**Submodule of**: [shapes](/api/shapes)

**Submodules**: [shapes_perimeter](/api/shapes_perimeter)

## Contents

- [area](#area)
- [square](#square)

## Module Procedures

### area

Pi times the square of the radius, with [square](/api/shapes_area#square).

**Attributes**: module

**Returns**: `real`

```fortran
function area(self) result(a)
```

**Arguments**

| Name | Type | Intent | Attributes | Description |
|------|------|--------|------------|-------------|
| `self` | class([circle](/api/shapes#circle)) | in |  | The circle. |

**Call graph**

```mermaid
flowchart LR
  area["area"] --> square["square"]
  classDef focus stroke-width:3px,font-weight:bold
  class area focus
  click square href "#square" "square"
```

**Interface**: [`area`](/api/shapes#area)

## Variables

| Name | Type | Attributes | Description |
|------|------|------------|-------------|
| `pi` | real | parameter | Pi. |

## Functions

### square

The square of a number.

**Attributes**: pure

**Returns**: `real`

```fortran
function square(x) result(y)
```

**Arguments**

| Name | Type | Intent | Attributes | Description |
|------|------|--------|------------|-------------|
| `x` | real | in |  | The number. |

**Call graph**

```mermaid
flowchart LR
  area["area"] --> square["square"]
  classDef focus stroke-width:3px,font-weight:bold
  class square focus
  click area href "shapes.html#area" "area"
```
