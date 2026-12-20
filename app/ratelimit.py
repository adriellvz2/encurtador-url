"""Rate limit simples em memória para a criação de links.

Janela deslizante de 60 segundos por usuário. É propositalmente simples:
funciona num processo só. Em produção, com várias instâncias, o certo
seria Redis ou o rate limit do gateway/proxy — ver README.

O limite vem de LINK_CREATE_RATE_LIMIT_PER_MINUTE (padrão 30) e é lido a
cada chamada, o que facilita testar sem reiniciar a aplicação.
"""

import os
import time
from collections import defaultdict, deque

WINDOW_SECONDS = 60

_hits: dict[int, deque[float]] = defaultdict(deque)


def _limit() -> int:
    try:
        return max(1, int(os.getenv("LINK_CREATE_RATE_LIMIT_PER_MINUTE", "30")))
    except ValueError:
        return 30


def check_rate_limit(user_id: int) -> bool:
    """True se pode criar; registra a tentativa quando permitido."""
    now = time.monotonic()
    hits = _hits[user_id]
    while hits and hits[0] <= now - WINDOW_SECONDS:
        hits.popleft()
    if len(hits) >= _limit():
        return False
    hits.append(now)
    return True


def reset_rate_limit() -> None:
    """Limpa o estado (usado nos testes)."""
    _hits.clear()
