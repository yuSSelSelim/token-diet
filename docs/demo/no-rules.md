# List vs Tuple

| | **list** | **tuple** |
|---|---|---|
| Mutability | Değiştirilebilir (mutable) | Değiştirilemez (immutable) |
| Sözdizimi | `[1, 2, 3]` | `(1, 2, 3)` |
| Metotlar | `append`, `remove`, `sort`… | Neredeyse yok (`count`, `index`) |
| Hashable | Hayır | Evet (elemanları hashable ise) |
| Bellek/hız | Biraz daha fazla bellek | Biraz daha hafif ve hızlı |

**Ne zaman hangisi?**

- **List:** Aynı türden, sayısı değişebilen öğeler koleksiyonu. Örn. kullanıcı listesi, okunan satırlar, sonradan eklenecek/silinecek veriler.
- **Tuple:** Sabit yapılı, anlamı konumdan gelen kayıtlar. Örn. `(x, y)` koordinatı, `(r, g, b)` rengi, fonksiyonun birden fazla değer döndürmesi. Ayrıca **dict anahtarı** veya **set elemanı** olarak kullanılabilir:

```python
grid = {(0, 0): "başlangıç", (2, 3): "hedef"}  # list olsaydı TypeError
```

Pratik kural: "Bu veri büyüyüp küçülecek mi?" → list. "Sabit bir kayıt/değer mi?" → tuple.

Not: Tuple'ın kendisi değişmezdir ama içindeki mutable nesne değişebilir: `t = ([1], 2); t[0].append(5)` çalışır.

---

# Mutable Default Argument Hatası

Varsayılan argüman değeri **fonksiyon tanımlandığında bir kez** oluşturulur, her çağrıda yeniden oluşturulmaz. Mutable bir nesne (list, dict, set) kullanırsanız tüm çağrılar aynı nesneyi paylaşır.

```python
def ekle(eleman, liste=[]):
    liste.append(eleman)
    return liste

print(ekle(1))  # [1]
print(ekle(2))  # [1, 2]  <- beklenen [2] idi!
print(ekle(3))  # [1, 2, 3]
```

## Çözüm: `None` kullanın

```python
def ekle(eleman, liste=None):
    if liste is None:
        liste = []
    liste.append(eleman)
    return liste

print(ekle(1))  # [1]
print(ekle(2))  # [2]
```

`if not liste:` yerine `is None` kontrolü yapın. Aksi halde kullanıcının bilerek geçirdiği boş liste de yok sayılır ve yeni liste oluşturulur.

## Diğer seçenekler

- **Immutable varsayılan:** `liste=()` gibi tuple kullanıp içeride `liste = list(liste)` ile kopyalayabilirsiniz.
- **Dataclass'larda:** `field(default_factory=list)` kullanın (zaten düz `[]` yazmak hata verir).

```python
from dataclasses import dataclass, field

@dataclass
class Sepet:
    urunler: list = field(default_factory=list)
```

**Özet:** Varsayılan değer olarak `[]`, `{}`, `set()` yazmayın; `None` verip fonksiyon içinde oluşturun.