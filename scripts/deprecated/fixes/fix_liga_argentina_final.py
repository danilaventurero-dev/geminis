"""
Script para consolidar definitivamente Liga Argentina.
Mueve los 32 partidos restantes de 'Liga Argentina' a 'Liga Profesional Argentina'
y elimina la liga sin mapeo.
"""
import asyncio
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from sqlalchemy import text

async def fix():
    cm = ConfigurationManager.load()
    db = DatabaseManager(cm.get_database_config())
    
    old_league_id = 'ed207d63-0762-4f5f-9a35-fbb3e7242edc'  # Liga Argentina (sin mapeo)
    new_league_id = '259f4632-6ab4-5fdc-8dbf-7fb0f6b85360'  # Liga Profesional Argentina (con mapeo)
    
    async with db._get_session() as session:
        # 1. Verificar cuántos partidos hay
        result = await session.execute(text("""
            SELECT COUNT(*) FROM matches WHERE league_id = :old_id
        """), {'old_id': old_league_id})
        count = result.scalar()
        
        print(f"Encontrados {count} partidos en 'Liga Argentina' (sin mapeo)")
        
        if count == 0:
            print("✅ No hay partidos que mover")
            return
        
        # 2. Mover partidos a Liga Profesional Argentina
        print(f"Moviendo {count} partidos a 'Liga Profesional Argentina'...")
        await session.execute(text("""
            UPDATE matches 
            SET league_id = :new_id
            WHERE league_id = :old_id
        """), {'old_id': old_league_id, 'new_id': new_league_id})
        
        # 3. Verificar que no quedan partidos
        result2 = await session.execute(text("""
            SELECT COUNT(*) FROM matches WHERE league_id = :old_id
        """), {'old_id': old_league_id})
        remaining = result2.scalar()
        
        if remaining > 0:
            print(f"❌ ERROR: Todavía quedan {remaining} partidos")
            await session.rollback()
            return
        
        # 4. Eliminar la liga vacía
        print("Eliminando liga 'Liga Argentina' vacía...")
        await session.execute(text("""
            DELETE FROM leagues WHERE id = :old_id
        """), {'old_id': old_league_id})
        
        # 5. Commit
        await session.commit()
        
        print(f"\n✅ Consolidación completada:")
        print(f"   - {count} partidos movidos a 'Liga Profesional Argentina'")
        print(f"   - Liga 'Liga Argentina' eliminada")
        
        # 6. Verificar resultado final
        result3 = await session.execute(text("""
            SELECT COUNT(*) FROM matches WHERE league_id = :new_id
        """), {'new_id': new_league_id})
        total = result3.scalar()
        print(f"   - Total partidos en 'Liga Profesional Argentina': {total}")

asyncio.run(fix())
