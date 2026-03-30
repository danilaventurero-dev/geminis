#!/usr/bin/env python3
"""Analizar por qué River vs Huracan no generó picks."""

# Del output del workflow:
# HURACAN vs RIVER PLATE:
#   xG: Home 0.92, Away 1.06
#   GL1.5: Modelo Over=58.9%, Mercado Over=55.7%
#   GL2.5: Modelo Over=31.8%, Mercado Over=30.5%
#   GL3.5: Modelo Over=13.9%, Mercado Over=14.6%
#   GL0.5: Modelo Over=86.2%, Mercado Over=82.8%
#   GL4.5: Modelo Over=5.1%, Mercado Over=5.7%
#   GL5.5: Modelo Over=1.6%, Mercado Over=2.9%

print("="*80)
print("ANÁLISIS: HURACAN vs RIVER PLATE")
print("="*80)
print()

print("xG calculados:")
print("  Home (Huracan): 0.92")
print("  Away (River): 1.06")
print("  Total xG: 1.98 goles esperados")
print()

print("="*80)
print("ANÁLISIS DE CADA LÍNEA DE GOL")
print("="*80)
print()

lines = [
    {"line": "0.5", "model": 86.2, "market": 82.8},
    {"line": "1.5", "model": 58.9, "market": 55.7},
    {"line": "2.5", "model": 31.8, "market": 30.5},
    {"line": "3.5", "model": 13.9, "market": 14.6},
    {"line": "4.5", "model": 5.1, "market": 5.7},
    {"line": "5.5", "model": 1.6, "market": 2.9},
]

print("Criterio de Value Bet: Edge ≥ 5%")
print("Edge = Prob Modelo - Prob Mercado")
print()

for line in lines:
    edge = line["model"] - line["market"]
    is_value = edge >= 5.0
    
    status = "✓ VALUE BET" if is_value else "✗ No value"
    
    print(f"GL{line['line']} OVER:")
    print(f"  Modelo: {line['model']}%")
    print(f"  Mercado: {line['market']}%")
    print(f"  Edge: {edge:+.1f}%")
    print(f"  {status}")
    print()

print("="*80)
print("CONCLUSIÓN")
print("="*80)
print()
print("Ninguna línea alcanza el umbral mínimo de 5% de edge.")
print()
print("La línea más cercana es GL1.5 OVER con 3.2% de edge,")
print("pero está por debajo del umbral de confianza mínimo.")
print()
print("Razón: El partido tiene xG bajo (1.98 total), lo que indica")
print("un partido cerrado y defensivo. Las odds del mercado ya")
print("reflejan correctamente esta expectativa, por lo que no hay")
print("valor suficiente para apostar.")
