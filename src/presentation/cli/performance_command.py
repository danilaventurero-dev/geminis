"""
Comando CLI para ver métricas de performance.
"""

import asyncio


class PerformanceCommand:
    """Comando para visualizar performance del sistema."""
    
    def run(self, args):
        """
        Ejecutar comando de performance.
        
        Args:
            args: Argumentos del CLI
            
        Returns:
            Exit code (0 = success, 1 = error)
        """
        print("\n📊 MÉTRICAS DE PERFORMANCE\n")
        
        try:
            # Importar script existente
            from view_performance import view_performance
            
            # Ejecutar
            asyncio.run(view_performance())
            
            return 0
            
        except Exception as e:
            print(f"\n❌ Error mostrando performance: {e}\n")
            return 1


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--last-30-days', action='store_true')
    parser.add_argument('--by-league', action='store_true')
    parser.add_argument('--by-edge', action='store_true')
    args = parser.parse_args()
    
    cmd = PerformanceCommand()
    exit(cmd.run(args))
