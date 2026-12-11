"""Transformer de "Attention Is All You Need" (Vaswani et al., 2017).

Version burda a proposito: prioriza que cada linea se pueda comparar con el paper.
Los TODO marcan lo que puedes mejorar.

Notacion de formas: B = batch, S = largo fuente, T = largo destino, D = d_model.
Mascaras booleanas: True = "si puede mirar".
"""

import math

import torch
from torch import nn


def scaled_dot_product_attention(q, k, v, mask=None, dropout=None):
    """Ec. 1 (sec. 3.2.1): softmax(QK^T / sqrt(d_k)) V."""
    d_k = q.size(-1)
    scores = q @ k.transpose(-2, -1) / math.sqrt(d_k)
    if mask is not None:
        scores = scores.masked_fill(~mask, float("-inf"))
    weights = scores.softmax(dim=-1)
    if dropout is not None:
        weights = dropout(weights)
    return weights @ v, weights


class MultiHeadAttention(nn.Module):
    """Sec. 3.2.2. Una cabeza a la vez, con sus propias proyecciones.

    TODO: vectorizar. Usa un solo Linear(D, D) para Q, K y V y separa las cabezas
    con .view() y .transpose() para calcularlas todas en una multiplicacion.
    """

    def __init__(self, d_model, h, dropout):
        super().__init__()
        assert d_model % h == 0, "d_model debe ser divisible entre h"
        d_k = d_model // h
        self.w_q = nn.ModuleList(nn.Linear(d_model, d_k, bias=False) for _ in range(h))
        self.w_k = nn.ModuleList(nn.Linear(d_model, d_k, bias=False) for _ in range(h))
        self.w_v = nn.ModuleList(nn.Linear(d_model, d_k, bias=False) for _ in range(h))
        self.w_o = nn.Linear(d_model, d_model, bias=False)
        self.dropout = nn.Dropout(dropout)

    def forward(self, query, key, value, mask=None):
        heads = []
        for w_q, w_k, w_v in zip(self.w_q, self.w_k, self.w_v):
            out, _ = scaled_dot_product_attention(
                w_q(query), w_k(key), w_v(value), mask, self.dropout
            )
            heads.append(out)
        return self.w_o(torch.cat(heads, dim=-1))


class FeedForward(nn.Module):
    """Ec. 2 (sec. 3.3): max(0, xW1 + b1)W2 + b2."""

    def __init__(self, d_model, d_ff, dropout):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(d_model, d_ff),
            nn.ReLU(),
            nn.Dropout(dropout),  # este dropout interno no esta en el paper
            nn.Linear(d_ff, d_model),
        )

    def forward(self, x):
        return self.net(x)


def positional_encoding(max_len, d_model):
    """Sec. 3.5: senos en las dimensiones pares, cosenos en las impares."""
    pos = torch.arange(max_len).unsqueeze(1)
    div = 10000 ** (torch.arange(0, d_model, 2) / d_model)
    pe = torch.zeros(max_len, d_model)
    pe[:, 0::2] = torch.sin(pos / div)
    pe[:, 1::2] = torch.cos(pos / div)
    return pe


class EncoderLayer(nn.Module):
    """Sec. 3.1: LayerNorm(x + Sublayer(x)).

    TODO: probar "pre-norm" (x + Sublayer(LayerNorm(x))) y comparar curvas.
    """

    def __init__(self, d_model, h, d_ff, dropout):
        super().__init__()
        self.self_attn = MultiHeadAttention(d_model, h, dropout)
        self.ff = FeedForward(d_model, d_ff, dropout)
        self.norm1 = nn.LayerNorm(d_model)
        self.norm2 = nn.LayerNorm(d_model)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x, src_mask):
        x = self.norm1(x + self.dropout(self.self_attn(x, x, x, src_mask)))
        return self.norm2(x + self.dropout(self.ff(x)))


class DecoderLayer(nn.Module):
    def __init__(self, d_model, h, d_ff, dropout):
        super().__init__()
        self.self_attn = MultiHeadAttention(d_model, h, dropout)
        self.cross_attn = MultiHeadAttention(d_model, h, dropout)
        self.ff = FeedForward(d_model, d_ff, dropout)
        self.norm1 = nn.LayerNorm(d_model)
        self.norm2 = nn.LayerNorm(d_model)
        self.norm3 = nn.LayerNorm(d_model)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x, memory, src_mask, tgt_mask):
        x = self.norm1(x + self.dropout(self.self_attn(x, x, x, tgt_mask)))
        # Atencion cruzada: Q sale del decoder; K y V, del encoder.
        x = self.norm2(x + self.dropout(self.cross_attn(x, memory, memory, src_mask)))
        return self.norm3(x + self.dropout(self.ff(x)))


class Transformer(nn.Module):
    """Figura 1. Los valores por defecto son chicos para entrenar en CPU.

    El modelo base del paper usa d_model=512, h=8, n_layers=6, d_ff=2048.
    """

    def __init__(self, vocab_size, d_model=128, h=4, n_layers=2, d_ff=512,
                 dropout=0.1, max_len=64, pad_id=0):
        super().__init__()
        self.d_model = d_model
        self.pad_id = pad_id
        self.embedding = nn.Embedding(vocab_size, d_model)
        self.register_buffer("pe", positional_encoding(max_len, d_model))
        self.encoder = nn.ModuleList(
            EncoderLayer(d_model, h, d_ff, dropout) for _ in range(n_layers))
        self.decoder = nn.ModuleList(
            DecoderLayer(d_model, h, d_ff, dropout) for _ in range(n_layers))
        self.dropout = nn.Dropout(dropout)
        self.out = nn.Linear(d_model, vocab_size, bias=False)

        for p in self.parameters():
            if p.dim() > 1:
                nn.init.xavier_uniform_(p)
        nn.init.normal_(self.embedding.weight, std=d_model ** -0.5)
        self.out.weight = self.embedding.weight  # sec. 3.4: pesos compartidos

    def embed(self, ids):
        x = self.embedding(ids) * math.sqrt(self.d_model)
        return self.dropout(x + self.pe[: ids.size(1)])

    def src_mask(self, src):
        return (src != self.pad_id)[:, None, :]  # (B, 1, S)

    def tgt_mask(self, tgt):
        T = tgt.size(1)
        causal = torch.ones(T, T, dtype=torch.bool, device=tgt.device).tril()
        return (tgt != self.pad_id)[:, None, :] & causal  # (B, T, T)

    def encode(self, src):
        mask = self.src_mask(src)
        x = self.embed(src)
        for layer in self.encoder:
            x = layer(x, mask)
        return x

    def decode(self, tgt, memory, src):
        src_mask, tgt_mask = self.src_mask(src), self.tgt_mask(tgt)
        x = self.embed(tgt)
        for layer in self.decoder:
            x = layer(x, memory, src_mask, tgt_mask)
        return self.out(x)  # logits (B, T, vocab)

    def forward(self, src, tgt):
        return self.decode(tgt, self.encode(src), src)

    @torch.inference_mode()
    def greedy_decode(self, src, bos_id, eos_id, max_new):
        """Genera token por token eligiendo siempre el mas probable.

        TODO: cachear K y V (ahora recalcula todo el prefijo en cada paso).
        TODO: beam search (sec. 6.1 usa beam de 4).
        """
        self.eval()
        memory = self.encode(src)
        ys = torch.full((src.size(0), 1), bos_id, dtype=torch.long, device=src.device)
        done = torch.zeros(src.size(0), dtype=torch.bool, device=src.device)
        for _ in range(max_new):
            nxt = self.decode(ys, memory, src)[:, -1].argmax(-1)
            nxt = nxt.masked_fill(done, self.pad_id)
            ys = torch.cat([ys, nxt[:, None]], dim=1)
            done |= nxt == eos_id
            if done.all():
                break
        return ys[:, 1:]
