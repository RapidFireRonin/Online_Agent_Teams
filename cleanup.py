"""Clean up all agents and data for a fresh start."""
import os
import shutil
from pathlib import Path

# Stop any running engine first
print("🧹 Cleaning up all agents and data...")

# Delete database
db_path = Path("browse_engine.db")
if db_path.exists():
    db_path.unlink()
    print("✅ Deleted database")

# Delete Browse_data folder on Desktop
desktop = Path.home() / "Desktop"
browse_data = desktop / "Browse_data"
if browse_data.exists():
    shutil.rmtree(browse_data)
    print(f"✅ Deleted {browse_data}")

print("\n🎉 Clean slate ready! Start the engine with: python app.py")
