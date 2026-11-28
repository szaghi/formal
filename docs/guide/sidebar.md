---
title: Sidebar Customization
---

# Sidebar Customization

## Single Sidebar vs. Multi-Sidebar

**Multi-sidebar** (recommended, FORMAL's default): different URL prefixes show different sidebar trees. When a user is on `/guide/*` they see only guide pages; on `/api/*` only API pages.

```typescript
// Multi-sidebar (object)
sidebar: {
  '/guide/': [ /* guide items */ ],
  '/api/':   [ /* api items */ ],
}
```

**Single sidebar**: the same sidebar appears everywhere.

```typescript
// Single sidebar (array)
sidebar: [
  { text: 'Guide', items: [...] },
  { text: 'API', items: [...] },
]
```

## Collapsible Groups

```typescript
{
  text: 'Section Name',
  collapsed: false,  // false = open by default, true = collapsed
  items: [
    { text: 'Page A', link: '/section/page-a' },
    { text: 'Page B', link: '/section/page-b' },
  ],
}
```

## Nested Groups

```typescript
{
  text: 'Applications',
  items: [
    {
      text: 'Solver A',
      collapsed: true,
      items: [
        { text: 'Overview', link: '/apps/solver-a/' },
        { text: 'CPU Backend', link: '/apps/solver-a/cpu' },
        { text: 'GPU Backend', link: '/apps/solver-a/gpu' },
      ],
    },
    { text: 'Solver B', link: '/apps/solver-b' },
  ],
}
```

## How the API Sidebar Auto-Updates

FORMAL writes `docs/api/_sidebar.json`, which `config.mts` imports:

```typescript
import apiSidebar from '../api/_sidebar.json'

sidebar: {
  '/api/': [
    {
      text: 'API Reference',
      items: [{ text: 'Overview', link: '/api/' }],
    },
    ...apiSidebar,  // spread auto-generated groups
  ],
}
```

When you re-run `formal generate`, the sidebar updates automatically with any new or removed modules. No manual editing of `config.mts` needed.

A submodule is nested under its parent's item, collapsed: under its ancestor module, or under its parent submodule
for a child (`submodule (ancestor:parent) name`). A group's top level stays the list of modules a user can `use`. The
submodule sits in its ancestor's group even when its source file is in another directory; a submodule whose ancestor
is not part of the project is a top-level item of its own group. The API index page (`index.md`) indents the same
nesting.

```json
{
  "text": "shapes",
  "link": "/api/src/lib/shapes",
  "items": [
    {
      "text": "shapes_area",
      "link": "/api/src/lib/shapes_area",
      "items": [{ "text": "shapes_perimeter", "link": "/api/src/lib/shapes_perimeter" }],
      "collapsed": true
    }
  ],
  "collapsed": true
}
```

## Mirroring Source Directory Structure

By default, modules are grouped by a human-readable classification (e.g. `Library / penf`, `Applications / SOLVER`). Passing `--mirror-sources` switches to real source directory paths as group names:

```bash
formal generate --mirror-sources
```

The sidebar groups then reflect the actual layout of the source tree:

```json
[
  {
    "text": "src/lib",
    "collapsed": true,
    "items": [
      { "text": "my_module", "link": "/api/src/lib/my_module" }
    ]
  },
  {
    "text": "src/app",
    "collapsed": true,
    "items": [
      { "text": "main_module", "link": "/api/src/app/main_module" }
    ]
  }
]
```

This keeps the sidebar consistent with the mirrored file layout produced by `--mirror-sources`.
