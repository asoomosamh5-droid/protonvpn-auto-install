# ABBAD INTEL — PART44.1: Approval Dependency Graph

## 1. Purpose

Directed acyclic graph (DAG) of OA-01 to OA-10 dependency relationships. Extracted from OA reconciliation report and operator decision package. Shows which approvals must precede others, enabling correct sequencing when operator provides sign-off.

---

## 2. Dependency Summary Table

| From (prerequisite) | To (dependent) | Dependency Reason | Type |
|---|---|---|---|
| — | OA-01 | No precondition | Root |
| OA-01 | OA-02 | OA-02 requires `json-sources:read` permission to exist first | Hard |
| OA-01 | OA-09 | OA-09 adds `require_permission("json-sources:read")` to GET endpoints — requires OA-01 permission to exist | Hard |
| OA-01 | OA-03 | OA-03 wildcard only meaningful if granular perms exist | Soft |
| OA-02 | OA-03 | OA-03 useful when create/update/delete perms defined | Soft |
| OA-04 | OA-10 | OA-10 Nginx config only needed if OA-04 rate limiting approved | Soft |
| OA-05 | OA-10 | OA-10 not needed if CSRF not implemented | Soft |
| OA-06 | OA-07 | OA-07 container restart requires new image from OA-06 | Hard |
| OA-08 | — | Independent (DB purge; related but separate) | Independent |
| OA-09 | — | Depends only on OA-01 | Independent |
| OA-10 | — | Depends only on OA-04 | Independent |

---

## 3. Dependency Graph

```mermaid
graph TD
    %% Root nodes
    OA-01[OA-01: json-sources:read permission<br/>(Root / no deps)]
    OA-04[OA-04: rate limiting middleware<br/>(Root / no deps)]
    OA-08[OA-08: purge auth_config from DB<br/>(Independent)] 
    OA-09[OA-09: auth on GET endpoints<br/>(Depends on OA-01)] 
    OA-10[OA-10: Nginx/CORS updates<br/>(Depends on OA-04)] 

    %% Chain: OA-01 → OA-02 → OA-03
    OA-01 --> OA-02[OA-02: granular create/update/delete perms]
    OA-02 --> OA-03[OA-03: wildcard json-sources:* support]
    OA-01 --> OA-09

    %% Rate limiting chain: OA-04 → OA-10
    OA-04 --> OA-10

    %% Runtime chain: OA-06 → OA-07
    OA-06[OA-06: rebuild backend image]
    OA-07[OA-07: restart production backend]
    OA-06 --> OA-07

    %% Cross-references
    style OA-01 fill:#lightblue,stroke:#333,stroke-width:2px
    style OA-04 fill:#lightblue,stroke:#333,stroke-width:2px
    style OA-06 fill:#lightblue,stroke:#333,stroke-width:2px
    style OA-02 fill:#orange,stroke:#333,stroke-width:2px
    style OA-03 fill:#orange,stroke:#333,stroke-width:2px
    style OA-04 fill:#orange,stroke:#333,stroke-width:2px
    style OA-05 fill:#orange,stroke:#333,stroke-width:2px
    style OA-08 fill:#orange,stroke:#333,stroke-width:2px
    style OA-09 fill:#orange,stroke:#333,stroke-width:2px
    style OA-10 fill:#orange,stroke:#333,stroke-width:2px
    style OA-07 fill:#lightgreen,stroke:#333,stroke-width:2px
    style OA-01 fill:#lightblue,stroke:#333,stroke-width:2px
```

---

## 4. Dependency Paths

### Path 1: Minimal (CONSERVATORY) — OA-01 only
```
OA-01 → OA-09
```
**Result**: READ endpoints protected with `json-sources:read`; WRITE endpoints still return 403 for all roles; no rate limiting/CSRF; no image restart; DB remains unchanged; OA-02/03/04/05/06/07/08/10 not deployed.

### Path 2: Full (SECURITY-MAX) — OA-01 → OA-02 → OA-03 + OA-04 → OA-10 + OA-06 → OA-07 → OA-08 (optional)
```
OA-01 → OA-02 → OA-03
OA-04 → OA-10
OA-06 → OA-07 → OA-08? (optional)
```
**Result**: Full PART43 remediation: read protected, write per-role, wildcard for admin, rate limiting, CSRF, rebuilt runtime.

### Path 3: Runtime-First (PRODUCTION-ACTIVATION) — OA-06 first
```
OA-06 → OA-07
```
**Result**: Image rebuilt and restarted; but all permission/rate limiting/CSRF code disabled (no OA-01/OA-02 etc. approved). Only redaction (already in source) active.

### Path 4: DB-Purge Only — OA-08 only
```
OA-08 only
```
**Result**: Only `auth_config` removed from DB `config` columns; nothing else changes. No endpoint protection, no RBAC, no runtime changes.

---

## 5. Key Dependency Rules

| Rule ID | Rule Text |
|---|---|
| D1 | OA-01 is prerequisite for OA-02, OA-03, OA-09. Cannot add granular permissions or enforce GET auth without read permission defined. |
| D2 | OA-04 and OA-10 are linked: if OA-04 approved, OA-10 can provide Nginx-level rate limiting headers/config. If OA-04 rejected, OA-10 is unnecessary. |
| D3 | OA-06 and OA-07 form mandatory deployment chain: image rebuild precedes container restart. Neither can deploy security fixes to production alone. |
| D4 | OA-08 is independent of OA-01/OA-02/OA-06/OA-07, but related to credential rotation (OA-07 template). DB purge does not require production restart. |
| D5 | OA-05 (CSRF) and OA-04 (rate limiting) are independent but both require production changes (image rebuild + restart). Can be approved separately but both need OA-06/OA-07 to deploy. |
| D6 | OA-03 (wildcard) is optional convenience — does not enable or disable any other OA; only meaningful if OA-01 and OA-02 already approved. |
| D7 | No OA-01 to OA-10 may be changed from PENDING to APPROVED without explicit operator sign-off. |

---

## 6. Graphical Summary

```
┌─────────────────────────────────────────────────────────────────┐
│                   OA DEPENDENCY DIRECTED GRAPH                     │
├─────────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │  OA-01      │  │  OA-04      │  │  OA-06      │              │
│  │ (Root)      │  │ (Root)      │  │ (Build)     │              │
│  └─────┬───────┘  └─────┬───────┘  └─────┬───────┘              │
│        │               │               │                       │
│        │               │               │                       │
│        ▼               ▼               ▼                       │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              │
│  │  OA-02      │  │  OA-05      │  └─────────────┘              │
│  │ (Perms)     │  │ (CSRF)      │                       │
│  └─────┬───────┘  └─────┬───────┘                       │
│        │                     OA-01 ──┐                   │
│        │                     │      │                   │
│        ▼                     ▼      ▼                   │
│  ┌─────────────┐  ┌─────────────┐                       │
│  │  OA-03      │  │  OA-09      │                       │
│  │ (Wildcard)  │  │ (GET auth)  │                       │
│  └─────┬───────┘  └─────┬───────┘                       │
│        │                       │                       │
│        │                       │                       │
│        ▼                       ▼                       │
│  ┌─────────────┐  ┌─────────────┐                       │
│  │  OA-10      │  └─────────────┘                       │
│  │ (Nginx/CORS)│                       │
│  └─────────────┘                       │
│                                         OA-04 ──┐        │
│                                                 ▼        │
│                                          OA-10 (Nginx/CORS) │
├─────────────────────────────────────────────────────────────────┤
│                OA-08: DB purge (Independent / standalone)           │
└─────────────────────────────────────────────────────────────────┘
```

---

## 7. Execution Sequence Logic

When operator approves:

1. **If only OA-01 approved**: Enable `json-sources:read` dependency on GET endpoints; 403 for unauthenticated/unauthorized; leave remaining OA pending.
2. **If OA-01 + OA-02 approved**: Enable granular perms; assign roles; OA-03 (wildcard) can follow.
3. **If OA-01 + OA-04 approved**: Add rate limiting at app layer + Nginx config (OA-10) if desired.
4. **If full approval**: Sequence: OA-01 → OA-02 → OA-03, OA-04 → OA-10, OA-06 → OA-07 → OA-08 (optional).
5. **If OA-06 approved only**: Build image; but no permission/rate limiting/CSRF code active in production.
6. **If OA-08 approved only**: DB migration to purge `auth_config`; other OAs remain pending.

---

## 8. Strict Sequence Constraints

| Constraint | Text |
|---|---|
| S1 | OA-01 must be approved **before** OA-02, OA-03, OA-09 can take effect (permission foundation). |
| S2 | OA-04 must be approved **before** OA-10 takes effect (Nginx rate limiting only needed if app-layer limiting approved). |
| S3 | OA-06 must be approved **before** OA-07 (restart with new image). |
| S4 | OA-08 can be executed at any time (DB migration independent of runtime). |
| S5 | OA-05 (CSRF) and OA-03 (wildcard) are soft — can be approved or rejected independently without blocking other OAs. |
| S6 | OA-09 (GET auth dependency) requires OA-01 to already exist; if OA-01 not approved, OA-09 remains meaningless. |
| S7 | No OA may be implemented until operator changes status from PENDING to APPROVED explicitly. |

---

## 9. Dependency Graph Conclusion

The OA dependency graph shows that:
- **2 root approvals**: OA-01 (permission) and OA-04 (rate limiting) — no prerequisites
- **3 deployment-dependent**: OA-02, OA-03, OA-05, OA-09 all require image restart (OA-06 + OA-07)
- **1 DB-independent**: OA-08 — can run separately
- **2 linked pairs**: OA-01↔OA-09 and OA-04↔OA-10
- **1 optional convenience**: OA-03 — only after OA-01 and OA-02

When operator provides sign-off, follow the dependency DAG to determine valid implementation sequences. No implementation may begin until all prerequisite OA are approved.