"""Data seeding script for NEWSINTEL PRO Phase 2.

Creates initial reference data:
- Countries (Middle East + Europe + Africa + Asia + Americas)
- Categories for news classification
- Default roles and permissions
- News sources (template entries)
"""

import asyncio
import sys

from sqlalchemy import select

from app.core.database import AsyncSessionLocal, engine, check_db_connection
from app.db.models import Country, Category, Role, Permission, RolePermission

# Country definitions: (code, name_en, name_ar, region)
COUNTRY_CODES = [
    # Middle East
    ("YE", "Yemen", "اليمن", "Middle East"),
    ("SA", "Saudi Arabia", "المملكة العربية السعودية", "Middle East"),
    ("AE", "United Arab Emirates", "الإمارات العربية المتحدة", "Middle East"),
    ("OM", "Oman", "سلطنة عمان", "Middle East"),
    ("QA", "Qatar", "قطر", "Middle East"),
    ("BH", "Bahrain", "البحرين", "Middle East"),
    ("KW", "Kuwait", "الكويت", "Middle East"),
    ("IQ", "Iraq", "العراق", "Middle East"),
    ("SY", "Syria", "سوريا", "Middle East"),
    ("LB", "Lebanon", "لبنان", "Middle East"),
    ("PS", "Palestine", "فلسطين", "Middle East"),
    ("IL", "Israel", "إسرائيل", "Middle East"),
    ("JO", "Jordan", "الأردن", "Middle East"),
    ("EG", "Egypt", "مصر", "Middle East"),
    ("LY", "Libya", "ليبيا", "Middle East"),
    ("SD", "Sudan", "السودان", "Middle East"),
    ("IR", "Iran", "إيران", "Middle East"),
    ("TR", "Turkey", "تركيا", "Middle East"),
    # Europe
    ("GB", "United Kingdom", "", "Europe"),
    ("FR", "France", "", "Europe"),
    ("DE", "Germany", "", "Europe"),
    ("IT", "Italy", "", "Europe"),
    ("ES", "Spain", "", "Europe"),
    ("RU", "Russia", "روسيا", "Europe"),
    # Americas
    ("US", "United States", "", "Americas"),
    ("CA", "Canada", "", "Americas"),
    ("BR", "Brazil", "", "Americas"),
    # Africa
    ("ZA", "South Africa", "", "Africa"),
    ("NG", "Nigeria", "", "Africa"),
    ("ET", "Ethiopia", "", "Africa"),
    # Asia
    ("CN", "China", "الصين", "Asia"),
    ("JP", "Japan", "اليابان", "Asia"),
    ("IN", "India", "الهند", "Asia"),
    ("KR", "South Korea", "كوريا الجنوبية", "Asia"),
]

# Default categories: {name, slug, color}
DEFAULT_CATEGORIES = [
    {"name": "Political", "slug": "political", "color": "#3b82f6"},
    {"name": "Military & Security", "slug": "military", "color": "#ef4444"},
    {"name": "Economic", "slug": "economic", "color": "#10b981"},
    {"name": "Humanitarian", "slug": "humanitarian", "color": "#f59e0b"},
    {"name": "Social Media", "slug": "social", "color": "#8b5cf6"},
    {"name": "Technology", "slug": "technology", "color": "#6366f1"},
    {"name": "Disasters", "slug": "disasters", "color": "#ec4899"},
    {"name": "Diplomatic", "slug": "diplomatic", "color": "#84cc16"},
    {"name": "Technology News", "slug": "tech-news", "color": "#a855f7"},
]

# Role permission assignments
ROLE_PERMISSIONS = {
    "VIEWER": ["news:read", "categories:read", "countries:read", "sources:read", "events:read", "media:read"],
    "EDITOR": ["news:read", "news:create", "news:update", "categories:read", "sources:read", "events:read", "media:read", "reports:read"],
    "ANALYST": ["news:read", "news:create", "news:update", "news:bookmark", "ai:summarize", "ai:translate", "ai:classify", "categories:read", "sources:read", "events:read", "reports:read", "users:read"],
    "ADMIN": ["users:read", "users:create", "users:update", "users:delete", "news:read", "news:create", "news:update", "news:delete",
              "categories:read", "categories:create", "categories:update", "categories:delete",
              "sources:read", "sources:create", "sources:update", "sources:delete",
              "events:read", "events:create", "events:update", "events:delete",
              "ai:summarize", "ai:translate", "ai:classify", "ai:detect_duplicates",
              "media:read", "media:upload", "reports:read", "reports:generate",
              "admin:access", "settings:read", "settings:update",
              "users:read", "users:create", "users:update"],
}

# Standalone top-level permissions
DEFAULT_PERMISSIONS = [
    "users:read", "users:create", "users:update", "users:delete",
    "news:read", "news:create", "news:update", "news:delete",
    "news:bookmark", "news:share",
    "sources:read", "sources:create", "sources:update", "sources:delete",
    "categories:read", "categories:create", "categories:update", "categories:delete",
    "events:read", "events:create", "events:update", "events:delete",
    "ai:summarize", "ai:translate", "ai:classify", "ai:detect_duplicates",
    "media:read", "media:upload",
    "reports:read", "reports:generate",
    "admin:access", "settings:read", "settings:update",
]


async def seed_countries():
    """Seed default countries monitored by the platform."""
    async with AsyncSessionLocal() as session:
        for code, name_en, name_ar, region in COUNTRY_CODES:
            # Check if already exists
            result = await session.execute(
                select(Country).where(Country.code == code)
            )
            if result.scalar_one_or_none():
                continue

            country = Country(
                code=code,
                name_en=name_en,
                name_ar=name_ar or "",
                region=region,
            )
            session.add(country)

        await session.commit()
        print(f"✓ Seeded {len(COUNTRY_CODES)} countries")


async def seed_categories():
    """Seed default news categories."""
    async with AsyncSessionLocal() as session:
        for cat in DEFAULT_CATEGORIES:
            result = await session.execute(
                select(Category).where(Category.slug == cat["slug"])
            )
            if result.scalar_one_or_none():
                continue

            category = Category(
                name=cat["name"],
                slug=cat["slug"],
                color=cat["color"],
            )
            session.add(category)

        await session.commit()
        print(f"✓ Seeded {len(DEFAULT_CATEGORIES)} categories")


async def seed_roles_and_permissions():
    """Seed default roles and permissions."""
    async with AsyncSessionLocal() as session:
        # Insert permissions
        for perm_name in DEFAULT_PERMISSIONS:
            result = await session.execute(
                select(Permission).where(Permission.name == perm_name)
            )
            if result.scalar_one_or_none():
                continue

            permission = Permission(name=perm_name)
            session.add(permission)

        # Define roles with permissions
        for role_name, perm_names in ROLE_PERMISSIONS.items():
            # Check if role exists
            result = await session.execute(select(Role).where(Role.name == role_name))
            existing_role = result.scalar_one_or_none()
            if existing_role:
                role = existing_role
            else:
                role = Role(name=role_name, description=f"{role_name} role")
                session.add(role)
                await session.flush()

            # Get permission IDs
            perm_ids = []
            for pname in perm_names:
                result = await session.execute(select(Permission).where(Permission.name == pname))
                perm = result.scalar_one_or_none()
                if perm:
                    perm_ids.append(perm.id)

            # Create RolePermission associations only if not existing
            for pid in perm_ids:
                result = await session.execute(
                    select(RolePermission).where(
                        RolePermission.role_id == role.id,
                        RolePermission.permission_id == pid,
                    )
                )
                if result.scalar_one_or_none():
                    continue

                rp = RolePermission(role_id=role.id, permission_id=pid)
                session.add(rp)

        await session.commit()
        print(f"✓ Seeded roles and permissions: {list(ROLE_PERMISSIONS.keys())}")


async def main():
    print("=== NEWSINTEL PRO Phase 2: Data Seeding ===\n")

    # Check database connection
    db_ok = await check_db_connection()
    if not db_ok:
        print("✗ Database connection failed")
        return

    print("✓ Database connection OK\n")

    # Seed in order: countries first, then categories, then roles/permissions
    try:
        await seed_countries()
    except Exception as e:
        print(f"✗ Error seeding countries: {e}")

    try:
        await seed_categories()
    except Exception as e:
        print(f"✗ Error seeding categories: {e}")

    try:
        await seed_roles_and_permissions()
    except Exception as e:
        print(f"✗ Error seeding roles/permissions: {e}")

    print("\n=== Data Seeding Complete ===")


if __name__ == "__main__":
    asyncio.run(main())
