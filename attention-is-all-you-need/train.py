"""Entrena el Transformer en la tarea de invertir secuencias.

    python train.py                 # entrenamiento completo
    python train.py --steps 100     # prueba rapida
"""

import argparse
import os
import time

import torch
from torch import nn

from transformer import Transformer
from transformer.data import BOS, EOS, PAD, VOCAB_SIZE, make_batch


def noam_lr(step, d_model, warmup):
    """Ec. 3 (sec. 5.3): sube lineal durante `warmup` pasos y luego baja."""
    step = max(step, 1)
    return d_model ** -0.5 * min(step ** -0.5, step * warmup ** -1.5)


@torch.inference_mode()
def accuracy(model, src, tgt):
    """Fraccion de secuencias generadas completas y sin ningun error."""
    expected = tgt[:, 1:]
    pred = model.greedy_decode(src, BOS, EOS, max_new=expected.size(1))
    pred = nn.functional.pad(pred, (0, expected.size(1) - pred.size(1)), value=PAD)
    return (pred == expected).all(dim=1).float().mean().item()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=1500)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--warmup", type=int, default=400)
    # 2 fue lo mas rapido en un i5-10310U con este modelo. Mide el tuyo con bench.py.
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    torch.set_num_threads(args.threads)

    model = Transformer(VOCAB_SIZE)
    print(f"parametros: {sum(p.numel() for p in model.parameters()):,}")

    # Hiperparametros de Adam y label smoothing: sec. 5.3 y 5.4.
    opt = torch.optim.Adam(model.parameters(), lr=1.0, betas=(0.9, 0.98), eps=1e-9)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: noam_lr(s, model.d_model, args.warmup))
    loss_fn = nn.CrossEntropyLoss(ignore_index=PAD, label_smoothing=0.1)

    val_src, val_tgt = make_batch(200, generator=torch.Generator().manual_seed(123))
    start = time.perf_counter()

    for step in range(1, args.steps + 1):
        model.train()
        src, tgt = make_batch(args.batch_size)
        logits = model(src, tgt[:, :-1])  # teacher forcing: entrada desplazada
        loss = loss_fn(logits.flatten(0, 1), tgt[:, 1:].flatten())
        opt.zero_grad()
        loss.backward()
        opt.step()
        sched.step()

        if step % 100 == 0 or step == args.steps:
            print(f"paso {step:5d} | loss {loss.item():.3f} | "
                  f"exactitud {accuracy(model, val_src, val_tgt):.1%} | "
                  f"{time.perf_counter() - start:.0f}s", flush=True)

    os.makedirs("checkpoints", exist_ok=True)
    torch.save(model.state_dict(), "checkpoints/reverse.pt")

    src, tgt = make_batch(3)
    for s, p in zip(src, model.greedy_decode(src, BOS, EOS, max_new=tgt.size(1))):
        print("entrada:", [t for t in s.tolist() if t != PAD])
        print("salida: ", [t for t in p.tolist() if t not in (PAD, EOS)])


if __name__ == "__main__":
    main()
