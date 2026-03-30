"""
Script para crear la tabla value_bets en la base de datos.

Esta tabla almacena las value bets detectadas con predicciones del modelo,
cuotas del mercado, cálculos de edge, y resultados reales para tracking.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import Base, ValueBetORM
from sqlalchemy import text


async def main():
    """Crear tabla value_bets."""
    
    print("\n" + "="*80)
    print("CREACIÓN DE TABLA: value_bets")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Verificar si la tabla ya existe
        async with db_manager._engine.begin() as conn:
            result = await conn.execute(
                text("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_schema = 'public' 
                        AND table_name = 'value_bets'
                    );
                """)
            )
            exists = result.scalar()
            
            if exists:
                print("⚠️  La tabla 'value_bets' ya existe")
                print("\n¿Deseas recrearla? (se perderán todos los datos)")
                response = input("Escribe 'SI' para confirmar: ").strip()
                
                if response != 'SI':
                    print("\nOperación cancelada")
                    return
                
                print("\n1. Eliminando tabla existente...")
                await conn.execute(text("DROP TABLE IF EXISTS value_bets CASCADE;"))
                print("   ✓ Tabla eliminada\n")
        
        # Crear tabla
        print("2. Creando tabla 'value_bets'...")
        async with db_manager._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all, tables=[ValueBetORM.__table__])
        
        print("   ✓ Tabla creada exitosamente\n")
        
        # Mostrar estructura
        print("3. Estructura de la tabla:\n")
        async with db_manager._engine.begin() as conn:
            result = await conn.execute(
                text("""
                    SELECT 
                        column_name,
                        data_type,
                        is_nullable,
                        column_default
                    FROM information_schema.columns
                    WHERE table_name = 'value_bets'
                    ORDER BY ordinal_position;
                """)
            )
            
            rows = result.fetchall()
            
            print(f"   {'Column':<30} {'Type':<20} {'Nullable':<10} {'Default':<20}")
            print("   " + "-"*80)
            
            for row in rows:
                col_name = row[0]
                data_type = row[1]
                nullable = row[2]
                default = row[3] if row[3] else ''
                
                print(f"   {col_name:<30} {data_type:<20} {nullable:<10} {default:<20}")
        
        print("\n" + "="*80)
        print("TABLA CREADA EXITOSAMENTE")
        print("="*80)
        print("\nAhora puedes guardar value bets detectadas en la base de datos.")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nOperación interrumpida por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
