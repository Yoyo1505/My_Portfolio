"""Tarea de juguete: invertir una secuencia. No requiere descargar datos.

TODO: cambiarlo por traduccion real (p. ej. Multi30k) con un tokenizador BPE.
"""

import torch

PAD, BOS, EOS = 0, 1, 2
N_SYMBOLS = 20
VOCAB_SIZE = 3 + N_SYMBOLS


def make_batch(batch_size, min_len=4, max_len=12, generator=None):
    """Regresa (src, tgt), donde tgt = BOS + src invertida + EOS, con padding."""
    lengths = torch.randint(min_len, max_len + 1, (batch_size,), generator=generator)
    src = torch.full((batch_size, max_len), PAD)
    tgt = torch.full((batch_size, max_len + 2), PAD)
    for i, n in enumerate(lengths.tolist()):
        seq = torch.randint(3, VOCAB_SIZE, (n,), generator=generator)
        src[i, :n] = seq
        tgt[i, 0] = BOS
        tgt[i, 1 : n + 1] = seq.flip(0)
        tgt[i, n + 1] = EOS
    longest = int(lengths.max())
    return src[:, :longest], tgt[:, : longest + 2]
