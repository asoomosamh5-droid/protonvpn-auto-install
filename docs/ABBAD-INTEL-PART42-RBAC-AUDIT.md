# ABBAD INTEL — PART42: RBAC Audit

## 1. Executive Summary
This audit documents the Role-Based Access Control implementation for JSON Source endpoints, identifies missing permissions, and proposes the minimal permission set required for each role.

**Finding**: No role has `json-sources:*` permissions. All mutation endpoints return 403 for every role including ADMIN.

## 2. Current Role Definitions

### 2.1 Database Roles (from seed_data.py and models)
```python
class UserRole(str, PyEnum):
    ADMIN = "admin"
    ANALYST = "analyst"
    EDITOR = "editor"
    VIEWER = "viewer"
```

### 2.2 Code-Defined ROLE_PERMISSIONS (deps.py:80-96)
```python
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "ADMIN": {
        "users:manage", "audit:read", "settings:manage",
        "sources:mutate", "collect:trigger", "events:review", "ai:use",
        "media:create", "cameras:mutate", "cameras:read",
        "satellites:mutate", "satellites:read",
    },
    "EDITOR": {
        "sources:mutate", "events:review", "ai:use", "media:create",
        "collect:trigger", "cameras:read",
        "satellites:read",
    },
    "ANALYST": {
        "events:review", "ai:use", "collect:trigger",
    },
    "VIEWER": set(),
}
```

### 2.3 Permission Resolution (deps.py:120-122)
```python
async def has_permission(user: User, permission: str) -> bool:
    roles = await get_effective_roles(user)
    return any(permission in ROLE_PERMISSIONS.get(r, set()) for r in roles)
```

### 2.4 Permission Dependency (deps.py:125-142)
```python
def require_permission(permission: str):
    async def _dep(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if not await has_permission(current_user, permission):
            # audit log + 403
            raise HTTPException(403, "Insufficient permissions")
        return current_user
    return _dep
```

## 3. JSON Source Endpoint Permission Requirements

| Endpoint | Method | Current Dependency | Required Permission |
|---|---|---|---|
| `/json-sources/` | GET | None (public) | — |
| `/json-sources/connectors` | GET | None (public) | — |
| `/json-sources/` | POST | `require_permission("json-sources:mutate")` | `json-sources:mutate` |
| `/json-sources/{id}` | GET | None (public) | — |
| `/json-sources/{id}` | PATCH | `require_permission("json-sources:mutate")` | `json-sources:mutate` |
| `/json-sources/{id}` | DELETE | `require_permission("json-sources:mutate")` | `json-sources:mutate` |
| `/json-sources/{id}/test` | POST | `require_permission("json-sources:test")` | `json-sources:test` |
| `/json-sources/{id}/preview` | POST | `require_permission("json-sources:preview")` | `json-sources:preview` |

## 4. Permission Gap Analysis

### 4.1 Current State
| Permission | ADMIN | EDITOR | ANALYST | VIEWER |
|---|---|---|---|---|
| `json-sources:mutate` | ❌ | ❌ | ❌ | ❌ |
| `json-sources:test` | ❌ | ❌ | ❌ | ❌ |
| `json-sources:preview` | ❌ | ❌ | ❌ | ❌ |
| `json-sources:read` (N/A) | N/A (public) | N/A (public) | N/A (public) | N/A (public) |

### 4.2 Resulting Behavior
- `POST /json-sources/` → 403 for ALL roles
- `PATCH /json-sources/{id}` → 403 for ALL roles  
- `DELETE /json-sources/{id}` → 403 for ALL roles
- `POST /json-sources/{id}/test` → 403 for ALL roles
- `POST /json-sources/{id}/preview` → 403 for ALL roles

**No role can create, edit, test, preview, or delete JSON sources.**

## 5. Proposed Permission Matrix

### 5.1 Minimal Permissions per Role (Proposed)

| Role | Read | Create | Update | Enable/Disable | Delete | Test/Preview | Notes |
|---|---|---|---|---|---|---|---|
| ADMIN | ✅ (public) | ✅ | ✅ | ✅ | ✅ | ✅ | Full access |
| EDITOR | ✅ (public) | ✅ | ✅ | ✅ | ❌ | ✅ | No hard delete |
| ANALYST | ✅ (public) | ❌ | ❌ | ❌ | ❌ | ✅ | Read + test/preview only |
| VIEWER | ✅ (public) | ❌ | ❌ | ❌ | ❌ | ❌ | Read only |

### 5.2 Permission Mapping to Code Permissions

| Operation | Code Permission | ADMIN | EDITOR | ANALYST | VIEWER |
|---|---|---|---|---|---|
| Create | `json-sources:mutate` | ✅ | ✅ | ❌ | ❌ |
| Update | `json-sources:mutate` | ✅ | ✅ | ❌ | ❌ |
| Delete | `json-sources:mutate` | ✅ | ❌ | ❌ | ❌ |
| Enable/Disable | `json-sources:mutate` | ✅ | ✅ | ❌ | ❌ |
| Test | `json-sources:test` | ✅ | ✅ | ✅ | ❌ |
| Preview | `json-sources:preview` | ✅ | ✅ | ✅ | ❌ |

### 5.3 Proposed ROLE_PERMISSIONS Update
```python
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "ADMIN": {
        "users:manage", "audit:read", "settings:manage",
        "sources:mutate", "collect:trigger", "events:review", "ai:use",
        "media:create", "cameras:mutate", "cameras:read",
        "satellites:mutate", "satellites:read",
        "json-sources:mutate", "json-sources:test", "json-sources:preview",
    },
    "EDITOR": {
        "sources:mutate", "events:review", "ai:use", "media:create",
        "collect:trigger", "cameras:read",
        "satellites:read",
        "json-sources:mutate", "json-sources:test", "json-sources:preview",
    },
    "ANALYST": {
        "events:review", "ai:use", "collect:trigger",
        "json-sources:test", "json-sources:preview",
    },
    "VIEWER": set(),
}
```

## 6. Role Assignment Verification

### 6.1 get_effective_roles (deps.py:105-117)
```python
async def get_effective_roles(user: User) -> set[str]:
    if user.is_superuser:
        return {"ADMIN"}
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(
            select(Role.name).join(UserRoleAssociation,
                                   UserRoleAssociation.role_id == Role.id)
            .where(UserRoleAssociation.user_id == user.id))).scalars().all()
    roles = {r.upper() for r in rows if r}
    return roles or {"ANALYST"}  # fallback for legacy accounts
```

### 6.2 Role Assignment Flow
1. User authenticates → `get_current_user` returns User
2. `require_permission("json-sources:mutate")` → calls `has_permission`
3. `has_permission` → calls `get_effective_roles` → queries DB for user roles
4. Checks if permission exists in any role's permission set
5. Returns 403 if no match; allows if match found

### 6.3 Default Behavior
- Superuser → ADMIN role (all permissions)
- No DB roles → fallback to ANALYST (no json-sources permissions)
- Legacy accounts without role assignment → ANALYST

## 7. Frontend Permission Handling

### 7.1 Current UI Behavior
- Buttons shown regardless of permission (edit, test, preview, delete)
- `handleError` catches 403 and shows `js_permissionDenied` message
- No proactive permission check before rendering buttons

### 7.2 Recommended Frontend Enhancement
- Add `useQuery` for user permissions on page load
- Conditionally render action buttons based on permissions
- Maintain backend enforcement as primary defense

## 8. Audit Logging

### 8.1 Current Implementation (deps.py:128-137)
```python
if not await has_permission(current_user, permission):
    try:
        from app.services.audit import log_action
        async with AsyncSessionLocal() as session:
            await log_action(session, user_id=current_user.id,
                             action="auth.permission_denied",
                             details={"permission": permission})
            await session.commit()
    except Exception:
        pass
    raise HTTPException(403, "Insufficient permissions")
```

### 8.2 Logged Events
- Every 403 due to missing permission is logged to `audit_logs` table
- Includes `user_id`, `action`, `details.permission`, `ip_address`, `user_agent`

## 9. Testing Strategy

### 9.1 Unit Tests Required
```python
async def test_admin_has_json_sources_mutate():
    admin = await create_user(role="ADMIN")
    assert await has_permission(admin, "json-sources:mutate")

async def test_editor_has_json_sources_mutate():
    editor = await create_user(role="EDITOR")
    assert await has_permission(editor, "json-sources:mutate")

async def test_analyst_no_json_sources_mutate():
    analyst = await create_user(role="ANALYST")
    assert not await has_permission(analyst, "json-sources:mutate")

async def test_analyst_has_test_permission():
    analyst = await create_user(role="ANALYST")
    assert await has_permission(analyst, "json-sources:test")

async def test_viewer_no_permissions():
    viewer = await create_user(role="VIEWER")
    assert not await has_permission(viewer, "json-sources:mutate")
    assert not await has_permission(viewer, "json-sources:test")
    assert not await has_permission(viewer, "json-sources:preview")
```

### 9.2 Endpoint Integration Tests
```python
async def test_create_json_source_admin():
    admin_token = await login_as("admin")
    response = await client.post("/json-sources/", headers={"Authorization": f"Bearer {admin_token}"}, json=...)
    assert response.status_code == 201

async def test_create_json_source_analyst_403():
    analyst_token = await login_as("analyst")
    response = await client.post("/json-sources/", headers={"Authorization": f"Bearer {analyst_token}"}, json=...)
    assert response.status_code == 403
```

## 10. Approval Required

| Change | File | Approval |
|---|---|---|
| Add `json-sources:mutate`, `json-sources:test`, `json-sources:preview` to ADMIN | `deps.py` | REQUIRED |
| Add `json-sources:mutate`, `json-sources:test`, `json-sources:preview` to EDITOR | `deps.py` | REQUIRED |
| Add `json-sources:test`, `json-sources:preview` to ANALYST | `deps.py` | REQUIRED |
| No changes to VIEWER | — | — |

**Note**: These changes only grant permissions in the code-defined map. Actual role assignment to users happens in the database via `UserRoleAssociation` table. Operator must ensure users have appropriate roles assigned.

## 11. Conclusion

The RBAC framework is correctly implemented but incomplete for JSON Sources. The minimal fix is adding three permissions (`json-sources:mutate`, `json-sources:test`, `json-sources:preview`) to the appropriate roles in `ROLE_PERMISSIONS`. This requires operator approval before implementation.