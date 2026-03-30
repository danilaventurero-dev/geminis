"""
Comando CLI para generar picks diarios.
"""

import asyncio
from datetime import date


class PredictCommand:
    """Comando para generar picks con odds automáticas."""
    
    def run(self, args):
        """
        Ejecutar comando de predicción.
        
        Args:
            args: Argumentos del CLI
            
        Returns:
            Exit code (0 = success, 1 = error)
        """
        print("\n[*] GENERANDO PICKS CON ODDS AUTOMATICAS\n")
        
        # Importar workflow existente
        from workflow_con_odds_automaticas import run_complete_workflow_with_auto_odds
        
        try:
            # Ejecutar workflow
            asyncio.run(run_complete_workflow_with_auto_odds(
                high_confidence_only=args.high_confidence,
                force_replace=args.force_replace
            ))
            
            print("\n[OK] Picks generados exitosamente\n")
            return 0
            
        except Exception as e:
            print(f"\n[ERROR] Error generando picks: {e}\n")
            return 1


if __name__ == '__main__':
    # Para testing directo
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--high-confidence', action='store_true')
    parser.add_argument('--force-replace', action='store_true')
    parser.add_argument('--date', default=None)
    args = parser.parse_args()
    
    cmd = PredictCommand()
    exit(cmd.run(args))
