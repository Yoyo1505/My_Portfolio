# Attention Is All You Need, desde cero

Implementación didáctica del Transformer de [Vaswani et al., 2017](https://arxiv.org/abs/1706.03762)
en PyTorch, pensada para entrenar en una laptop sin GPU.

## Uso

```bash
pip install -r requirements.txt
python -m pytest -q     # pruebas
python bench.py         # cuántos hilos convienen en tu equipo
python train.py         # entrena a invertir secuencias
```

## Del paper al código

| Paper | Qué es | Código (`transformer/model.py`) |
|---|---|---|
| 3.1, fig. 1 | Encoder y decoder | `EncoderLayer`, `DecoderLayer`, `Transformer` |
| 3.2.1, ec. 1 | Atención de producto punto escalado | `scaled_dot_product_attention` |
| 3.2.2 | Atención multi-cabeza | `MultiHeadAttention` |
| 3.3, ec. 2 | Red feed-forward | `FeedForward` |
| 3.4 | Embeddings y pesos compartidos | `Transformer.embed`, `Transformer.__init__` |
| 3.5 | Codificación posicional | `positional_encoding` |
| 5.3, ec. 3 | Adam y calendario de learning rate | `train.py` |
| 5.4 | Dropout y label smoothing | `model.py`, `train.py` |

## Resultados

Con la configuración por defecto (925,568 parámetros, 1500 pasos, 2 hilos) en un
Intel i5-10310U: **94 % de secuencias invertidas sin ningún error** sobre 200 ejemplos
de validación, en unos 6 minutos.

## Diferencias con el paper

- Modelo mucho más chico: `d_model=128`, 4 cabezas, 2 capas (el paper: 512, 8, 6).
- `warmup` de 400 pasos en lugar de 4000.
- Un dropout extra dentro de la red feed-forward.
- Tarea de juguete en lugar de traducción inglés-alemán/francés.

## Pendientes, en orden sugerido

- [ ] Vectorizar `MultiHeadAttention` y medir la mejora con `bench.py`
- [ ] Graficar los pesos de atención (en esta tarea debe verse la antidiagonal)
- [ ] Quitar la codificación posicional y explicar qué pasa
- [ ] Comparar post-norm (paper) contra pre-norm
- [ ] Caché de K y V en la generación
- [ ] Beam search
- [ ] Traducción real con tokenizador BPE
