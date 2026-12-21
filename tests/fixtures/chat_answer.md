**list vs tuple**
- `list`: mutable, `[1, 2]`. Ekle/sil/değiştir olur. Homogeneous, değişen koleksiyon için (ör. kullanıcı listesi).
- `tuple`: immutable, `(1, 2)`. Sabit yapı, "record" gibi (ör. `(x, y)`, `(lat, lon)`). Hashable (içindekiler de hashable ise) → dict key / set elemanı olabilir. Biraz daha az memory, biraz daha hızlı oluşturma.
- Kural: veri değişecekse list, sabit ve anlamlı bir sıra/yapıysa tuple.

**Mutable default argument**
Default değer fonksiyon tanımlanırken bir kez oluşturulur → her çağrıda aynı obje paylaşılır:

```python
def add(x, lst=[]):
    lst.append(x)
    return lst

add(1)  # [1]
add(2)  # [1, 2]  ← beklenmeyen
```

Fix: default `None`, içeride yeni obje oluştur:

```python
def add(x, lst=None):
    if lst is None:
        lst = []
    lst.append(x)
    return lst
```

`dict`, `set` için de aynı. `if not lst` kullanma: boş list verilirse de yeni list oluşur, caller'ın objesi ezilir. `is None` kullan.
