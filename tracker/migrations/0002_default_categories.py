"""Data migration: create the default categories shared by all users."""

from django.db import migrations

DEFAULT_CATEGORIES = [
    # (name, kind, icon, colour)
    ("Groceries", "expense", "🛒", "#22C55E"),
    ("Rent & Housing", "expense", "🏠", "#6366F1"),
    ("Transport", "expense", "🚌", "#0EA5E9"),
    ("Eating Out", "expense", "🍔", "#F97316"),
    ("Utilities", "expense", "💡", "#EAB308"),
    ("Health", "expense", "💊", "#EF4444"),
    ("Entertainment", "expense", "🎬", "#A855F7"),
    ("Shopping", "expense", "🛍️", "#EC4899"),
    ("Education", "expense", "📚", "#14B8A6"),
    ("Other", "expense", "📦", "#64748B"),
    ("Salary", "income", "💼", "#16A34A"),
    ("Freelance", "income", "💻", "#2563EB"),
    ("Gifts", "income", "🎁", "#DB2777"),
    ("Other Income", "income", "💰", "#0D9488"),
]


def create_defaults(apps, schema_editor):
    Category = apps.get_model("tracker", "Category")
    for name, kind, icon, color in DEFAULT_CATEGORIES:
        Category.objects.get_or_create(
            owner=None, name=name, kind=kind, defaults={"icon": icon, "color": color}
        )


def remove_defaults(apps, schema_editor):
    Category = apps.get_model("tracker", "Category")
    Category.objects.filter(
        owner=None, name__in=[name for name, *_ in DEFAULT_CATEGORIES], transactions__isnull=True
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("tracker", "0001_initial")]

    operations = [migrations.RunPython(create_defaults, remove_defaults)]
