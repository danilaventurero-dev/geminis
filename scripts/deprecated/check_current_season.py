import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.football_data_client import FootballDataClient

async def main():
    FOOTBALL_DATA_API_KEY = "def2cb66b5c74dc5be24e85dcf4d0fe4"
    client = FootballDataClient(FOOTBALL_DATA_API_KEY)
    
    print("\n" + "="*80)
    print("VERIFICACIÓN DE TEMPORADA ACTUAL")
    print("="*80 + "\n")
    
    # Verificar temporada 2024
    print("1. Consultando La Liga 2024-2025...")
    matchday_2024 = await client.get_current_matchday("la_liga", 2024)
    print(f"   Jornada actual temporada 2024: {matchday_2024}\n")
    
    # Verificar temporada 2025
    print("2. Consultando La Liga 2025-2026...")
    matchday_2025 = await client.get_current_matchday("la_liga", 2025)
    print(f"   Jornada actual temporada 2025: {matchday_2025}\n")
    
    print("="*80)
    print("CONCLUSIÓN")
    print("="*80)
    
    if matchday_2025:
        print(f"\n✓ Temporada activa: 2025-2026")
        print(f"✓ Jornada actual: {matchday_2025}")
        print(f"\nNecesitamos sincronizar la temporada 2025-2026, no la 2024-2025\n")
    else:
        print(f"\n✓ Temporada activa: 2024-2025")
        print(f"✓ Jornada actual: {matchday_2024}\n")
    
    await client.close()

asyncio.run(main())
