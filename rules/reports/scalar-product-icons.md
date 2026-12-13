# Scalar Product Icons

A system configuration diagram that shows a Scalar product shows it with the product's icon.
The icon set is vendored at `templates/scalar-cloud-icons/` (plugin root): seven components,
each in four styles that sit beside a cloud's own icons, plus draw.io libraries and standard
diagrams. Its `ICON_GUIDELINES.md` is the design rule this file applies.

## When It Applies

- **Applies** to a diagram of how the system is deployed or runs — infrastructure, network,
  deployment topology, runtime / container view, cluster topology, DR topology — drawn as a
  Mermaid `flowchart`, in which a Scalar product is a deployed component.
- **Does not apply** to sequence, ER, class and state diagrams, domain stories, context maps or
  any diagram whose nodes are concepts rather than deployed components. Those name the product in
  text.
- A diagram without a Scalar product is unaffected. Never add a Scalar product to a diagram in
  order to show an icon.

## Products

| Icon ID | Label | Use it for |
|---------|-------|------------|
| `ScalarDB_Cluster` | ScalarDB Cluster | The ScalarDB Cluster nodes |
| `ScalarDB_Saga` | ScalarDB Saga | The ScalarDB Saga server |
| `ScalarDB_Analytics` | ScalarDB Analytics | The ScalarDB Analytics server |
| `ScalarDL_Ledger` | ScalarDL Ledger | The ScalarDL Ledger |
| `ScalarDL_Auditor` | ScalarDL Auditor | The ScalarDL Auditor |
| `Scalar_Envoy` | Scalar Envoy | The Envoy proxy in front of ScalarDB Cluster (indirect client mode) or ScalarDL |
| `Scalar_Manager` | Scalar Manager | The Scalar Manager monitoring and management UI |

Anything else has **no icon** and stays a plain labelled node: ScalarDB Core embedded in an
application (draw the application), the Schema Loader job, a client SDK, the backend databases,
and every non-Scalar component. Never stand in one product's icon for another, and never use an
icon for a component the design does not deploy.

## Style

One style per diagram, chosen by the cloud the diagram depicts:

| Diagram depicts | Style |
|-----------------|-------|
| AWS | `aws` |
| Azure | `azure` |
| Google Cloud | `gcp` |
| OCI | `oci` |
| No single cloud — `local`, on-premises, a cloud-neutral view, or one diagram spanning clouds | `gcp` (flat, no backing tile; readable on a light and a dark page) |

Styles are never mixed in one diagram. For a multi-cloud design prefer one diagram per cloud,
each in its own style.

## Drawing the Diagram

1. **Install the style into the project** — once per style; rerunning is harmless:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/tools/lib/scalar_icons.py" install <project_dir> \
     --style <aws|azure|gcp|oci> --for reports/<dir>/<report>.md
   ```

   It copies the style's SVG files to `reports/assets/scalar-icons/<style>/` and prints one
   Mermaid node per product, with the image path relative to the report named by `--for`.

2. **Use the printed node** in the `flowchart`, as an image node:

   ```text
   flowchart LR
       App["Order Service"] --> ScalarEnvoy
       subgraph EKS["Amazon EKS (private subnets)"]
           ScalarEnvoy@{ img: "../assets/scalar-icons/aws/Scalar_Envoy_AWS.svg", label: "Scalar Envoy", pos: "b", w: 56, h: 56, constraint: "on" }
           ScalarDBCluster@{ img: "../assets/scalar-icons/aws/ScalarDB_Cluster_AWS.svg", label: "ScalarDB Cluster", pos: "b", w: 56, h: 56, constraint: "on" }
       end
       ScalarEnvoy --> ScalarDBCluster
       ScalarDBCluster --> OrderDb[("Aurora PostgreSQL")]
   ```

- The image path is **relative to the report**, never absolute and never a path into the plugin:
  the report must render on another machine.
- The label is the product name from the table, in English in every output language; a short
  qualifier may follow it (`"ScalarDB Cluster (3 pods)"`). The icon carries no text, so the label
  is required.
- A second instance of a product takes its own node ID and the same image
  (`ScalarDBClusterDr@{ img: … }`).
- Keep `w` and `h` equal, 56 by default and never below 32.
- Do not recolor, crop, overlay or redraw an icon, and do not remove its Scalar logo badge.
- Everything else in @rules/reports/mermaid-best-practices.md still holds; an image node counts toward
  the node limit.

## Rendering

A missing image fails the whole diagram, so the path is checked and the image embedded:

| Where | What happens |
|-------|--------------|
| Writing the report | `hooks/validate-mermaid.sh` rejects an image path that is absolute or does not resolve from the report |
| `full-report.html` (`tools/build-report.py`) | Images are embedded as data URIs — the file stays self-contained; `full-report.md` keeps a re-based path |
| Docs site (`tools/docs-site.sh`) | Images are embedded as data URIs |
| `mmdc` and any renderer that cannot resolve a relative path | Embed first: `python3 tools/lib/scalar_icons.py inline <file> -o <copy>`, then render the copy |

An image that cannot be read is drawn as a plain labelled box and reported on stderr.

## draw.io

Mermaid stays the diagram of record. When the user asks for an editable configuration diagram,
add `--drawio` to the install command: it copies the cloud's `Scalar_<Cloud>_library.xml` and
`Scalar_on_<Cloud>.drawio` to `reports/assets/scalar-icons/drawio/`. Start from the standard
diagram's layout and replace its components with the design's own.

## Grounding

The icons and the standard diagrams are **drawing material, not a source of product facts**.
Which components are deployed, where, in how many replicas and on which backend is decided from
the version-pinned bundle (@rules/knowledge/okf-knowledge-bundle.md) and, for the platform,
@rules/knowledge/okf-k8s-tf-bundle.md — never from the icon set's README or its sample diagrams.
