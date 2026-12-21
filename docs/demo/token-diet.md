**list vs tuple**

- `list`: mutable (değiştirilebilir), `[1, 2]`; eleman ekle/sil/değiştir. Homojen, boyutu değişen koleksiyonlar için.
- `tuple`: immutable, `(1, 2)`; hashable (elemanlar da hashable ise) → dict key / set elemanı olabilir. Biraz daha az bellek, biraz daha hızlı oluşturma. Sabit yapılı, heterojen kayıtlar için (`(x, y)`, `(name, age)`, fonksiyondan çoklu dönüş değeri).
- Kural: veri değişecekse `list`, değişmemesi gerekiyorsa (veya key olacaksa) `tuple`. Not: tuple içindeki mutable nesne (ör. list) yine değiştirilebilir.

**Mutable default argument**

Default değer fonksiyon tanımlanırken bir kez oluşturulur, her çağrıda aynı nesne paylaşılır:

```python
def add(x, items=[]):
    items.append(x)
    return items

add(1)  # [1]
add(2)  # [1, 2]  ← beklenmeyen
```

Çözüm: `None` kullan, içeride yeni nesne oluştur:

```python
def add(x, items=None):
    if items is None:
        items = []
    items.append(x)
    return items
```

`if not items` yerine `is None` kullan; yoksa çağıranın verdiği boş list de yok sayılır. Immutable default'lar (`0`, `""`, `()`, `None`) güvenlidir.