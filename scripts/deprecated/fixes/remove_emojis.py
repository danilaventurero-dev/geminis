#!/usr/bin/env python3
"""Remover emojis de auto_update_system.py para compatibilidad con Windows."""

# Mapeo de emojis a texto ASCII
EMOJI_MAP = {
    '⏳': '[WAIT]',
    '✓': '[OK]',
    '✗': '[ERROR]',
    '⚠️': '[WARN]',
    '✅': '[WIN]',
    '❌': '[LOSS]',
    '⚽': '[LIVE]',
    '💰': '[MONEY]',
    '📊': '[STATS]',
    '🎯': '[TARGET]',
    '🔴': '[LIVE]',
    '⚪': '[VOID]',
}

with open('auto_update_system.py', 'r', encoding='utf-8') as f:
    content = f.read()

for emoji, replacement in EMOJI_MAP.items():
    content = content.replace(emoji, replacement)

with open('auto_update_system.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Emojis removidos exitosamente")
