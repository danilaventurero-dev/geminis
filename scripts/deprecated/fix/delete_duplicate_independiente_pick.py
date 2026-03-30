#!/usr/bin/env python3
"""
Eliminar pick duplicado de Independiente vs Union Santa Fe.
Pick #78 (GL1.5 OVER) es el duplicado incorrecto.
El correcto es Pick #54 (GL1.5 UNDER).
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def delete_pick():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    pick_id_to_delete = 78
    
    print('\n' + '='*80)
    print('ELIMINAR PICK DUPLICADO')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Verificar el pick antes de eliminar
        query = text("""
            SELECT 
                pick_id,
                home_team,
                away_team,
                goal_line,
                bet_type,
                opening_odds,
                result,
                profit_loss
            FROM value_picks
            WHERE pick_id = :pick_id
        """)
        
        result = await session.execute(query, {'pick_id': pick_id_to_delete})
        pick = result.fetchone()
        
        if not pick:
            print(f"✗ Pick #{pick_id_to_delete} no encontrado\n")
            await db.close()
            return
        
        print(f"Pick a eliminar:")
        print(f"  Pick #{pick[0]}")
        print(f"  {pick[1]} vs {pick[2]}")
        print(f"  GL{pick[3]} {pick[4].upper()} @ {pick[5]}")
        print(f"  Resultado: {pick[6]}")
        print(f"  Profit/Loss: {pick[7]:+,.0f} CLP" if pick[7] else "  Profit/Loss: N/A")
        print()
        
        # Confirmar
        confirm = input("¿Confirmar eliminación? (si/no): ").strip().lower()
        
        if confirm != 'si':
            print("\n✗ Operación cancelada\n")
            await db.close()
            return
        
        # Eliminar
        delete_query = text("""
            DELETE FROM value_picks
            WHERE pick_id = :pick_id
        """)
        
        await session.execute(delete_query, {'pick_id': pick_id_to_delete})
        await session.commit()
        
        print(f"\n✓ Pick #{pick_id_to_delete} eliminado correctamente\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(delete_pick())
