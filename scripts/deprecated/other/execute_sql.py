#!/usr/bin/env python3
"""
Script para ejecutar SQL contra la base de datos.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def execute_sql_file(filename: str):
    """Ejecutar un archivo SQL."""
    
    # Leer el archivo SQL
    with open(filename, 'r', encoding='utf-8') as f:
        sql_content = f.read()
    
    # Separar statements por punto y coma (excepto dentro de funciones)
    # Para simplificar, dividimos por CREATE/ALTER/INSERT/UPDATE/DELETE al inicio de línea
    import re
    
    # Dividir por comandos SQL principales
    statements = []
    current_statement = []
    in_function = False
    
    for line in sql_content.split('\n'):
        # Detectar inicio de función
        if 'CREATE OR REPLACE FUNCTION' in line or 'CREATE FUNCTION' in line:
            in_function = True
        
        # Detectar fin de función
        if in_function and line.strip().startswith('$$ LANGUAGE'):
            in_function = False
            current_statement.append(line)
            statements.append('\n'.join(current_statement))
            current_statement = []
            continue
        
        # Si no estamos en función y encontramos un comando SQL principal
        if not in_function and re.match(r'^\s*(CREATE|ALTER|INSERT|UPDATE|DELETE|DROP)', line, re.IGNORECASE):
            if current_statement:
                statements.append('\n'.join(current_statement))
            current_statement = [line]
        else:
            current_statement.append(line)
    
    # Agregar el último statement
    if current_statement:
        statements.append('\n'.join(current_statement))
    
    # Limpiar statements vacíos y comentarios
    statements = [s.strip() for s in statements if s.strip() and not s.strip().startswith('--')]
    
    # Configuración de base de datos
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    
    try:
        await db.initialize()
        
        print(f"Ejecutando {len(statements)} statements desde {filename}...\n")
        
        async with db._get_session() as session:
            for i, statement in enumerate(statements, 1):
                try:
                    # Mostrar preview del statement
                    preview = statement[:80].replace('\n', ' ')
                    print(f"{i}/{len(statements)}: {preview}...")
                    
                    await session.execute(text(statement))
                    await session.commit()
                    print(f"  ✓ Ejecutado\n")
                except Exception as e:
                    print(f"  ✗ Error: {e}\n")
                    # Continuar con los siguientes statements
        
        print("✓ SQL ejecutado exitosamente")
        
    except Exception as e:
        print(f"✗ Error ejecutando SQL: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Uso: python execute_sql.py <archivo.sql>")
        sys.exit(1)
    
    sql_file = sys.argv[1]
    
    if not os.path.exists(sql_file):
        print(f"Error: El archivo {sql_file} no existe")
        sys.exit(1)
    
    asyncio.run(execute_sql_file(sql_file))
