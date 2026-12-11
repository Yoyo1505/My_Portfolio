"""Pruebas de comportamiento. Deben seguir pasando cuando optimices el modelo."""

import torch
import torch.nn.functional as F

from transformer import Transformer, positional_encoding, scaled_dot_product_attention
from transformer.data import BOS, EOS, PAD, VOCAB_SIZE, make_batch


def test_atencion_coincide_con_pytorch():
    q, k, v = (torch.randn(2, 5, 8) for _ in range(3))
    ours, weights = scaled_dot_product_attention(q, k, v)
    torch.testing.assert_close(ours, F.scaled_dot_product_attention(q, k, v))
    torch.testing.assert_close(weights.sum(-1), torch.ones(2, 5))


def test_codificacion_posicional():
    pe = positional_encoding(10, 16)
    torch.testing.assert_close(pe[0, 0::2], torch.zeros(8))
    torch.testing.assert_close(pe[0, 1::2], torch.ones(8))
    torch.testing.assert_close(pe[3, 0], torch.sin(torch.tensor(3.0)))


def test_el_decoder_no_ve_el_futuro():
    torch.manual_seed(0)
    model = Transformer(VOCAB_SIZE).eval()
    src, tgt = make_batch(2, min_len=8, max_len=8)
    changed = tgt.clone()
    changed[:, 5:] = 3
    torch.testing.assert_close(model(src, tgt)[:, :5], model(src, changed)[:, :5])


def test_el_padding_no_cambia_la_salida():
    torch.manual_seed(0)
    model = Transformer(VOCAB_SIZE).eval()
    src, tgt = make_batch(2, min_len=6, max_len=6)
    padded = F.pad(src, (0, 4), value=PAD)
    torch.testing.assert_close(model(src, tgt), model(padded, tgt))


def test_formas():
    model = Transformer(VOCAB_SIZE)
    src, tgt = make_batch(4)
    assert model(src, tgt[:, :-1]).shape == (4, tgt.size(1) - 1, VOCAB_SIZE)
    assert model.greedy_decode(src, BOS, EOS, max_new=5).size(1) <= 5
