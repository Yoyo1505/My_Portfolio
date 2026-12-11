"""Mide cuanto tarda un paso de entrenamiento segun el numero de hilos."""

import statistics
import time

import torch
from torch import nn

from transformer import Transformer
from transformer.data import PAD, VOCAB_SIZE, make_batch


def main():
    torch.manual_seed(0)
    model = Transformer(VOCAB_SIZE)
    opt = torch.optim.Adam(model.parameters(), lr=1e-4)
    src, tgt = make_batch(64, min_len=12, max_len=12)

    def step():
        logits = model(src, tgt[:, :-1])
        loss = nn.functional.cross_entropy(
            logits.flatten(0, 1), tgt[:, 1:].flatten(), ignore_index=PAD)
        opt.zero_grad()
        loss.backward()
        opt.step()

    # Dos rondas alternando el orden, para que el calentamiento del
    # procesador no favorezca siempre a los mismos.
    times = {n: [] for n in (1, 2, 4, 8)}
    for order in ((1, 2, 4, 8), (8, 4, 2, 1)):
        for n in order:
            torch.set_num_threads(n)
            for _ in range(3):
                step()
            for _ in range(15):
                t = time.perf_counter()
                step()
                times[n].append(time.perf_counter() - t)

    for n, ts in times.items():
        print(f"hilos {n}: {statistics.median(ts) * 1000:6.1f} ms por paso")


if __name__ == "__main__":
    main()
