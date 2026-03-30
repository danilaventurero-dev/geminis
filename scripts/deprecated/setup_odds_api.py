"""
Script interactivo para configurar The Odds API.

Este script te guía paso a paso para:
1. Registrarte en The Odds API
2. Configurar tu API key
3. Probar la conexión
4. Hacer tu primera detección de value bets
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.the_odds_api_client import TheOddsAPIClient


def print_header(text):
    """Imprimir header bonito."""
    print("\n" + "="*80)
    print(text.center(80))
    print("="*80 + "\n")


def print_step(number, text):
    """Imprimir paso numerado."""
    print(f"\n{'='*80}")
    print(f"PASO {number}: {text}")
    print(f"{'='*80}\n")


async def test_api_key(api_key):
    """Probar API key."""
    client = TheOddsAPIClient(api_key)
    
    try:
        print("Probando conexión con The Odds API...")
        sports = await client.get_sports()
        
        if sports:
            print(f"✅ Conexión exitosa!")
            print(f"✅ Encontrados {len(sports)} deportes disponibles")
            
            # Buscar La Liga
            laliga = next((s for s in sports if 'spain' in s['key'].lower()), None)
            if laliga:
                print(f"✅ La Liga disponible: {laliga['key']}")
            
            # Mostrar cuota
            quota = client.get_quota_info()
            if quota['requests_remaining'] is not None:
                print(f"\n📊 Requests restantes este mes: {quota['requests_remaining']}/500")
            
            return True
        else:
            print("❌ No se pudieron obtener deportes")
            return False
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False
    finally:
        await client.close()


async def main():
    """Script principal."""
    
    print_header("CONFIGURACIÓN DE THE ODDS API")
    
    print("Este script te ayudará a configurar The Odds API para detectar value bets.\n")
    print("⏱️  Tiempo estimado: 5-10 minutos")
    print("💰 Costo: GRATIS (500 requests/mes)")
    
    input("\nPresiona Enter para continuar...")
    
    # Paso 1: Registro
    print_step(1, "REGISTRO EN THE ODDS API")
    
    print("1. Abre tu navegador y ve a: https://the-odds-api.com/")
    print("2. Click en 'Get API Key' (botón naranja arriba derecha)")
    print("3. Completa el registro:")
    print("   - Email")
    print("   - Password")
    print("   - Acepta términos")
    print("4. Confirma tu email (revisa inbox y spam)")
    print("5. Haz login en https://the-odds-api.com/")
    print("6. Copia tu API Key del dashboard")
    
    input("\n¿Ya tienes tu API Key? Presiona Enter para continuar...")
    
    # Paso 2: Ingresar API Key
    print_step(2, "CONFIGURAR API KEY")
    
    print("Pega tu API Key aquí:")
    print("(Formato: xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx)\n")
    
    api_key = input("API Key: ").strip()
    
    if not api_key or len(api_key) < 20:
        print("\n❌ API Key inválida. Debe tener al menos 20 caracteres.")
        print("Ejecuta el script nuevamente cuando tengas tu API Key.")
        return
    
    # Paso 3: Probar conexión
    print_step(3, "PROBAR CONEXIÓN")
    
    success = await test_api_key(api_key)
    
    if not success:
        print("\n❌ No se pudo conectar con The Odds API")
        print("\nPosibles causas:")
        print("- API Key incorrecta (verifica que la copiaste completa)")
        print("- Sin conexión a internet")
        print("- Cuota mensual agotada")
        return
    
    # Paso 4: Guardar en .env
    print_step(4, "GUARDAR CONFIGURACIÓN")
    
    save = input("\n¿Guardar API Key en .env? (s/n): ").strip().lower()
    
    if save == 's':
        env_path = Path(__file__).parent.parent / '.env'
        
        # Leer .env actual
        with open(env_path, 'r') as f:
            content = f.read()
        
        # Reemplazar placeholder
        if 'THE_ODDS_API_KEY=PASTE_YOUR_API_KEY_HERE' in content:
            content = content.replace(
                'THE_ODDS_API_KEY=PASTE_YOUR_API_KEY_HERE',
                f'THE_ODDS_API_KEY={api_key}'
            )
        elif 'THE_ODDS_API_KEY=' in content:
            # Ya existe, actualizar
            import re
            content = re.sub(
                r'THE_ODDS_API_KEY=.*',
                f'THE_ODDS_API_KEY={api_key}',
                content
            )
        else:
            # Añadir al final
            content += f'\n\n# The Odds API\nTHE_ODDS_API_KEY={api_key}\n'
        
        # Guardar
        with open(env_path, 'w') as f:
            f.write(content)
        
        print("✅ API Key guardada en .env")
    else:
        print("⚠️  API Key no guardada. Deberás ingresarla cada vez.")
    
    # Paso 5: Siguiente paso
    print_step(5, "¡LISTO PARA USAR!")
    
    print("✅ Configuración completada exitosamente!\n")
    print("Ahora puedes:")
    print("\n1. Detectar value bets en vivo:")
    print("   py scripts/detect_value_bets_live.py")
    print("\n2. Ver partidos próximos con cuotas:")
    print("   py src/the_odds_api_client.py")
    print("\n3. Leer la documentación:")
    print("   docs/THE_ODDS_API_SETUP.md")
    
    print("\n" + "="*80)
    print("💡 CONSEJO".center(80))
    print("="*80)
    print("\nCon 500 requests/mes puedes:")
    print("- Analizar 1-2 jornadas por semana")
    print("- Cubrir toda la temporada de La Liga")
    print("- Incluso añadir 2-3 ligas más")
    print("\n¡Usa tus requests sabiamente!")
    print("="*80 + "\n")
    
    # Preguntar si quiere probar ahora
    test_now = input("¿Quieres detectar value bets ahora? (s/n): ").strip().lower()
    
    if test_now == 's':
        print("\n🚀 Ejecutando detección de value bets...\n")
        print("="*80 + "\n")
        
        # Importar y ejecutar
        from scripts.detect_value_bets_live import main as detect_main
        await detect_main()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Proceso interrumpido por el usuario")
    except Exception as e:
        print(f"\n\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
