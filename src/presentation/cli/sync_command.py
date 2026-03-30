"""
Comando CLI para sincronización de datos.
"""

import asyncio


class SyncCommand:
    """Comando para sincronizar datos desde APIs."""
    
    def run(self, args):
        """
        Ejecutar comando de sincronización.
        
        Args:
            args: Argumentos del CLI
            
        Returns:
            Exit code (0 = success, 1 = error)
        """
        print("\n🔄 SINCRONIZANDO DATOS\n")
        
        try:
            if args.update_results:
                # Actualizar resultados de ayer
                print("📊 Actualizando resultados...\n")
                from auto_update_system import sync_and_update
                asyncio.run(sync_and_update())
                
            elif args.calendars:
                # Sincronizar calendarios completos
                print("📅 Sincronizando calendarios...\n")
                from sync_calendars import main as sync_calendars
                asyncio.run(sync_calendars())
                
            elif args.leagues:
                # Sincronizar ligas específicas
                print(f"⚽ Sincronizando ligas: {', '.join(args.leagues)}\n")
                # TODO: Implementar sincronización por liga
                print("⚠️  Funcionalidad en desarrollo")
                
            else:
                print("❌ Debes especificar --update-results, --calendars o --leagues")
                return 1
            
            print("\n✅ Sincronización completada\n")
            return 0
            
        except Exception as e:
            print(f"\n❌ Error en sincronización: {e}\n")
            return 1


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--leagues', nargs='+')
    parser.add_argument('--update-results', action='store_true')
    parser.add_argument('--calendars', action='store_true')
    args = parser.parse_args()
    
    cmd = SyncCommand()
    exit(cmd.run(args))
