# 8 everyday requests, both answers

Claude Code with Claude Opus 5.6, first without and then with the plugins installed
the way you would install them. Nothing edited, nothing left out. Together: answers 38% shorter, 25% fewer output tokens, 22% less time, 6% lower cost.
One run each is a demonstration, not a measurement; those are in [BENCHMARKS.md](BENCHMARKS.md).
We ran the token-diet side twice: after the first run we changed the sentence about language, and these are the answers of the second. We checked the
code of the bug fix and the refactoring with hidden tests: both versions pass. The read filter had nothing to do: Claude searched the
log and the JSON file with `grep` and Python instead of reading them.

## React'te useEffect neden iki kez çalışıyor?

**With token-diet** (1,065 characters, 5 s, $0.046)

> Büyük ihtimalle `<StrictMode>` yüzünden: React 18 ve sonrası, geliştirme ortamında her bileşeni bağlar, söker ve yeniden bağlar (effect → temizlik → effect). Amaç, eksik temizlik kodunu erkenden ortaya çıkarmak. Canlı sürümde (production) bu olmaz.
>
> Çözüm StrictMode'u kapatmak değil, effect'e temizlik eklemek:
>
> ```jsx
> useEffect(() => {
>   const ctrl = new AbortController();
>   fetch(url, { signal: ctrl.signal })
>     .then(r => r.json())
>     .then(setData)
>     .catch(e => { if (e.name !== "AbortError") setError(e); });
>   return () => ctrl.abort();
> }, [url]);
> ```
>
> Abonelik ve zamanlayıcılarda da aynısı geçerli: `removeEventListener`, `clearInterval`. Satın alma gibi bir kez olması gereken işleri effect'e değil, olay işleyicisine (ör. `onClick`) koy.
>
> Canlı sürümde de iki kez çalışıyorsa olası nedenler:
> - Bağımlılık değişiyor: dizi hiç verilmemiş ya da içinde her render'da yeniden oluşan bir nesne veya fonksiyon var.
> - Bileşen gerçekten yeniden bağlanıyor: `key` değişiyor ya da üst bileşen onu koşullu gösteriyor.
> - Bileşen sayfada iki yerde kullanılıyor.

<details>
<summary>Claude Code alone (2,266 characters, 9 s, $0.054)</summary>

> Büyük ihtimalle sebep **React Strict Mode**. React 18 ve sonrasında, geliştirme ortamında `<StrictMode>` açıkken React her bileşeni ilk mount'ta bilerek şu sırayla çalıştırır:
>
> 1. Effect çalışır (setup)
> 2. Cleanup çalışır
> 3. Effect tekrar çalışır (setup)
>
> Amaç, eksik cleanup'ları erkenden ortaya çıkarmaktır. **Production build'de bu olmaz**, effect mount'ta bir kez çalışır.
>
> ## Ne yapmalı?
>
> Doğru soru "nasıl bir kez çalıştırırım?" değil, "effect'im tekrar çalışsa da nasıl doğru davranır?" olmalı. Çözüm genellikle cleanup yazmaktır.
>
> **Abonelik, event listener veya timer:**
> ```jsx
> useEffect(() => {
>   const id = setInterval(tick, 1000);
>   return () => clearInterval(id);
> }, []);
> ```
>
> **Veri çekme:**
> ```jsx
> useEffect(() => {
>   const controller = new AbortController();
>
>   fetch(`/api/users/${userId}`, { signal: controller.signal })
>     .then(res => res.json())
>     .then(setUser)
>     .catch(err => {
>       if (err.name !== 'AbortError') setError(err);
>     });
>
>   return () => controller.abort();
> }, [userId]);
> ```
> Network sekmesinde yine iki istek görürsünüz, ama ilki iptal edilir. TanStack Query veya SWR gibi kütüphaneler tekrar eden istekleri sizin yerinize birleştirir.
>
> **Kullanıcı eylemleri (satın alma, form gönderme):** Bunları effect'e değil, event handler'a (`onClick`, `onSubmit`) koyun.
>
> **Uygulama başına bir kez çalışacak kod:** Bileşenin dışına, modül seviyesine alın.
>
> ## Strict Mode değilse
>
> Production'da da tekrarlanıyorsa şunlara bakın:
>
> - **Bağımlılık dizisi yok:** `useEffect(fn)` her render'dan sonra çalışır.
> - **Bağımlılık değişiyor:** Render sırasında oluşturulan nesne, dizi ve fonksiyonlar her seferinde yeni referans alır. Örneğin `[{ id }]` yerine `[id]` kullanın.
> - **Bileşen yeniden mount oluyor:** `key` değişiyor, koşullu render ediliyor veya bileşen başka bir bileşenin içinde tanımlanmış olabilir.
> - **Bileşen iki yerde render ediliyor:** Her kopya kendi effect'ini çalıştırır.
>
> ## Kaçınılması gerekenler
>
> - **`useRef` ile "zaten çalıştı" kontrolü:** Genellikle asıl sorunu, yani eksik cleanup'ı gizler.
> - **`<StrictMode>`'u kaldırmak:** Sebebi doğrulamak için geçici olarak kapatabilirsiniz, ama kalıcı çözüm olarak önerilmez.
>
> Effect'inizin kodunu paylaşırsanız sizin durumunuzdaki sebebi ve uygun çözümü söyleyebilirim.

</details>

## What's the difference between git reset and git revert, and which one should I use on a shared branch?

**With token-diet** (1,145 characters, 4 s, $0.043)

> Use `git revert` on a shared branch.
>
> - **`git revert <commit>`** adds a new commit that undoes an earlier one. History stays intact, so teammates just pull as usual and you keep a record of the undo. The cost is a noisier history and possible conflicts if later commits touched the same lines.
> - **`git reset <commit>`** moves your branch pointer back, dropping later commits from the branch. History is cleaner, but if those commits were already pushed, you'd need a force-push. That can wipe out others' work, and teammates who still have the old commits may bring them back by merging.
>
> Use reset for local commits you haven't pushed:
> - `--soft`: keeps changes staged
> - `--mixed` (default): keeps changes, unstaged
> - `--hard`: discards them. Uncommitted changes to tracked files are generally unrecoverable, while dropped commits can usually be recovered through `git reflog` for a while.
>
> Two revert caveats:
> - Reverting a merge needs `git revert -m 1 <merge>`, and merging that branch again later won't bring its changes back unless you first revert the revert.
> - Revert doesn't remove data from history. If you pushed a secret, rotate it.

<details>
<summary>Claude Code alone (1,817 characters, 6 s, $0.044)</summary>

> **Use `git revert` on a shared branch.** It undoes changes without rewriting history that others may already have pulled.
>
> | | `git reset` | `git revert` |
> |---|---|---|
> | What it does | Moves the branch pointer back to an earlier commit | Adds a new commit that undoes an earlier one |
> | History | Rewritten: later commits drop off the branch | Preserved: the original and the undo are both visible |
> | Pushing | Needs a force push if the commits were already pushed | Normal push |
> | Best for | Local, unpushed commits | Commits that have been pushed or shared |
>
> **On a shared branch**
>
> ```bash
> git revert <sha>              # undo one commit
> git revert <old>^..<new>      # undo a range, including <old>
> git revert -m 1 <merge-sha>   # undo a merge, keeping the first parent's side
> git push
> ```
>
> If you reset and force-push instead, teammates' local branches diverge from the remote. You can wipe out commits they've pushed, and the ones you removed can come back when someone merges their old copy.
>
> After you revert a merge, merging the same branch again won't bring those changes back, because Git considers them already merged. You need to revert the revert first.
>
> **On local, unpushed commits**
>
> ```bash
> git reset --soft HEAD~1    # drop the commit, keep changes staged
> git reset HEAD~1           # drop the commit, keep changes unstaged (--mixed, the default)
> git reset --hard HEAD~1    # drop the commit and discard the changes
> ```
>
> Be careful with `--hard`: it also deletes uncommitted changes to tracked files, which Git generally can't recover. Commits you've reset away can usually be found with `git reflog` for a while.
>
> **If you pushed a secret**, reverting isn't enough because it stays in the history. Rotate the credential first, then coordinate a history rewrite with your team if you need one.

</details>

## Küçük bir kişisel blog için PostgreSQL mi SQLite mı kullanmalıyım?

**With token-diet** (1,361 characters, 7 s, $0.050)

> **SQLite kullan.** Küçük bir kişisel blogda PostgreSQL'in üstünlükleri pek işine yaramaz, bakım yükü ise sana kalır.
>
> **SQLite'ın artıları**
> - Ayrı sunucu, kullanıcı ya da parola yönetimi yoktur; tüm veritabanı tek bir dosyadır.
> - Az bellek harcar, en ucuz sunucuda bile rahat çalışır.
> - Okumada çok hızlıdır; blog trafiğinin neredeyse tamamı da okumadır.
>
> **PostgreSQL'in artıları**
> - Aynı anda çok sayıda yazma işlemini kaldırır; SQLite'ta aynı anda tek yazma yapılabilir.
> - Birden fazla uygulama sunucusu aynı veritabanına ağ üzerinden bağlanabilir.
> - Veri türleri, yetkilendirme ve eklentiler bakımından daha zengindir.
>
> **Şu durumlarda PostgreSQL seç:**
> - Siteyi diski kalıcı olmayan bir yerde barındıracaksan (Vercel gibi sunucusuz ortamlar, bazı konteyner servisleri). Buralarda SQLite dosyası silinebilir.
> - Birden fazla sunucu kullanacaksan ya da yoğun yazma bekliyorsan.
> - Kullanacağın blog yazılımı SQLite'ı desteklemiyorsa.
>
> SQLite'ta WAL modunu aç (`PRAGMA journal_mode=WAL;`), böylece okuma ve yazma birbirini bekletmez. Yedeği de dosyayı doğrudan kopyalayarak değil, `sqlite3 blog.db ".backup yedek.db"` ile al; site çalışırken düz kopyalama bozuk yedek üretebilir.
>
> Yazıları yalnızca sen yazacaksan ve yorum ya da üyelik olmayacaksa veritabanına hiç gerek kalmayabilir: Hugo veya Astro gibi bir statik site üreticisi ve Markdown dosyaları yeter.

<details>
<summary>Claude Code alone (1,286 characters, 6 s, $0.046)</summary>

> **SQLite kullan.** Küçük bir kişisel blogda neredeyse her istek okuma, yazma ise ara sıra yeni yazı eklemekten ibaret. SQLite bu yükü rahatça kaldırır.
>
> - **Bakım yok:** Ayrı bir sunucu, kullanıcı, parola veya bağlantı ayarı gerekmez. Veritabanı tek bir dosyadır.
> - **Ucuz:** En küçük VPS'te bile çalışır, yönetilen veritabanı ücreti ödemezsin.
> - **Kolay yedekleme:** `sqlite3 blog.db ".backup yedek.db"` yeterli. Site çalışırken dosyayı düz `cp` ile kopyalama, bozuk yedek alabilirsin.
>
> Başlarken WAL modunu aç (`PRAGMA journal_mode=WAL;`). Böylece okumalar ve yazmalar birbirini engellemez.
>
> **Şu durumlarda PostgreSQL seç:**
> - Barındırma ortamının diski kalıcı değilse (Vercel gibi serverless platformlar veya kalıcı disk eklenmemiş konteynerler). SQLite dosyan silinebilir, en sık yapılan hata da budur.
> - Uygulama birden fazla sunucuda aynı anda çalışacaksa.
> - Kullandığın blog yazılımı SQLite'ı desteklemiyorsa.
> - Asıl amacın PostgreSQL öğrenmekse.
>
> İleride ihtiyaç doğarsa PostgreSQL'e geçmek bu ölçekte genellikle zor olmaz, özellikle de bir ORM kullanıyorsan.
>
> Yazıları yalnızca sen ekleyeceksen ve yorum ya da üyelik gibi özellikler istemiyorsan, veritabanına hiç ihtiyacın olmayabilir: Markdown dosyaları ve Hugo ya da Astro gibi bir statik site üreticisi daha da basit olur.

</details>

## stats klasöründeki bazı fonksiyonlar yanlış sonuç veriyor. Hataları bulup düzelt, testlerin geçtiğinden emin ol. Testleri değiştirme.

**With token-diet** (573 characters, 10 s, $0.071)

> 6/6 test geçiyor. pytest kurulu olmadığı için test fonksiyonlarını doğrudan Python'la çalıştırdım; test dosyasına dokunmadım.
>
> `stats/core.py` içindeki düzeltmeler:
> - `mean`: toplam `n - 1` yerine `n`'e bölünüyor; `variance` da bu yüzden yanlıştı, artık doğru.
> - `median`: eleman sayısı çiftse ortadaki iki değerin ortalaması alınıyor.
> - `mode`: boş listede hata vermek yerine `None`, eşitlikte en küçük değeri döndürüyor.
>
> Eşitlik kuralı dosyanın başındaki açıklamada yazıyor ama testlerde yok; onu, tek elemanlı ve negatif sayılı listeleri ayrıca denedim, sonuçlar doğru.

<details>
<summary>Claude Code alone (916 characters, 13 s, $0.080)</summary>

> `stats/core.py` içindeki üç hatalı fonksiyonu düzelttim ve 6 testin hepsi geçiyor. Test dosyasına dokunmadım.
>
> - **`mean`**: Toplamı `n - 1`'e bölüyordu, artık `n`'e bölüyor. Eski hali tek elemanlı listede sıfıra bölme hatası da veriyordu.
> - **`median`**: Çift uzunluktaki listelerde yalnızca ortadaki iki değerin büyüğünü döndürüyordu, artık ikisinin ortalamasını alıyor.
> - **`mode`**: Boş listede hata veriyordu, artık `None` döndürüyor. Eşitlik durumunda da ilk karşılaştığı değeri döndürüyordu. Dosyanın başındaki açıklamaya uygun olarak artık en küçüğünü döndürüyor.
>
> `variance` fonksiyonunun kendisi doğruydu, yalnızca `mean` yüzünden yanlış sonuç veriyordu.
>
> **Testlerin çalıştırılması:** Bu ortamda `pytest` kurulu olmadığı için test fonksiyonlarını doğrudan Python ile çalıştırdım. `mode`'daki eşitlik durumunu mevcut testler kapsamıyor. Onu ayrıca denedim: `mode([3,3,1,1,2])` doğru şekilde `1` döndürüyor.

</details>

## report.py works but it is full of repetition. Clean it up without changing behaviour, and make sure the tests pass.

**With token-diet** (572 characters, 12 s, $0.076)

> 4/4 tests pass. pytest isn't installed, so I ran the test functions directly with Python.
>
> - `_line`: new shared helper for the default, strip, 20-character cut and `-` placeholder.
> - `user_line` / `product_line`: one-line calls that differ only in keys and value format.
> - `build_report`: a single `join` instead of repeated appends.
>
> Output also matched the original on empty lists, `None`, zero, negative, NaN and overlong names. One difference: a price of an unsupported type, such as a string, still raises an error, but it may be `ValueError` instead of `TypeError`.

<details>
<summary>Claude Code alone (1,007 characters, 20 s, $0.096)</summary>

> I've cleaned up `report.py` without changing its behaviour, and all 4 tests pass.
>
> **What changed**
> - `user_line` and `product_line` were nearly the same function. They shared the "unknown" fallback, trimming, the 20-character cut and the `-` for missing values. That logic now lives in one helper, `_format_line`, and each function is a single call to it.
> - The only real difference between them is how the value is formatted: plain text for age, two decimals for price. That is now passed in as an argument.
> - The 20-character limit is now a named constant, `MAX_LABEL_LENGTH`.
> - `build_report` has the same logic, just shorter.
>
> The existing tests don't cover long names, blank names or unusual prices. I compared the old and new versions on 146 inputs that include those cases, and the output was identical.
>
> Your default `python3` (Homebrew 3.14) doesn't have pytest installed, so I ran the tests with `/usr/bin/python3 -m pytest`, which does. The test functions also pass on 3.14 when called directly.

</details>

## The Salt Road'un 4. bölümü yayına çıkmamış. ingest.log ve workers.log dosyalarına bakıp nedenini söyler misin?

**With token-diet** (1,304 characters, 13 s, $0.115)

> 4. bölüm, Galce (`cy`) altyazı videoya gömülürken takılmış: işi yapan `enc-07` makinesinde gereken "Noto Sans Cymru" yazı tipi bulunamamış, yerine geçecek bir yazı tipi de yokmuş.
>
> - 3 Kasım 08:04 UTC'de bölüm sisteme alınmış (`AST-30259`, iş `tx-58213`). Ses ve video aşamaları sorunsuz bitmiş.
> - 08:08–08:10 arasında altyazı gömme (`subtitle-burn`) üç kez denenmiş, üçü de aynı yazı tipi uyarısının ardından `exit=1` ile bitmiş (`workers.log:228-260`).
> - 08:10:18'de deneme hakkı dolunca iş `parked` durumuna alınmış (`workers.log:261`). Yayın aşamasına hiç geçmemiş; logda sonrasında bu işle ilgili kayıt yok.
>
> **Çözüm:** Yazı tipini `enc-07`'ye kurun (ya da altyazı ayarında kurulu olan ve Galce harfleri, özellikle ŵ/ŷ'yi destekleyen bir yazı tipi seçin), sonra `tx-58213`'ü elle yeniden başlatın. Deneme hakkı bittiği için kendiliğinden devam etmesi beklenmez.
>
> **Loglardan anlaşılmayanlar:**
> - Yazı tipi diğer makinelerde var mı, belli değil. Bu, logdaki tek Galce altyazılı iş ve `enc-07`'nin de tek işi. İşi başka makineye vermek bu yüzden çözüm olmayabilir; önce hepsini kontrol edin.
> - "Noto Sans Cymru" adı yanlış yazılmış da olabilir, çünkü bildiğim kadarıyla Noto ailesinde böyle bir yazı tipi yok. Galce harfleri normal "Noto Sans" zaten destekliyor. Kurmadan önce ayardaki adı doğrulayın.

<details>
<summary>Claude Code alone (2,062 characters, 16 s, $0.116)</summary>

> Bölüm yayına çıkmamış çünkü **Galce altyazıyı videoya gömme (`subtitle-burn`) aşaması, gereken font bulunamadığı için üç kez başarısız olmuş**. Ardından iş park edilmiş, `package` ve `publish` aşamalarına hiç geçmemiş.
>
> **Olay sırası (3 Kasım 2026, UTC)**
>
> | Saat | Olay | Kaynak |
> |---|---|---|
> | 08:04:14 | "The Salt Road ep04" (AST-30259), `tx-58213` işiyle ve `subtitles=cy` (Galce) ile alınmış | `ingest.log:19` |
> | 08:05–08:08 | `probe`, `audio-normalise` ve `video-encode` enc-05'te sorunsuz bitmiş | `workers.log:194-226` |
> | 08:08:18 | `subtitle-burn` enc-07'de başlamış: `failed to find "Noto Sans Cymru", no usable fallback` | `workers.log:228-229` |
> | 08:08:58, 08:09:38, 08:10:18 | Üç deneme de `exit=1` ile bitmiş | `workers.log:241, 247, 260` |
> | 08:10:18 | `state=parked retries_exhausted` | `workers.log:261` |
>
> Diğer işlerde de `"Arial" not found` uyarıları var, ama onlarda yerine DejaVu Sans kullanılmış. Bu işte yedek font da bulunamamış. Loglardaki `lease renewal timed out` hataları ise başka işlere ait, bu bölümle ilgisi yok.
>
> **Loglardan kesinleşmeyen nokta:** Font yalnızca enc-07'de mi eksik, yoksa tüm worker'larda mı, bilinmiyor. Üç deneme de enc-07'de yapılmış ve bu worker logda başka hiçbir işte görünmüyor. Bu bölüm aynı zamanda logdaki tek Galce altyazılı içerik.
>
> **Çözüm için öneriler**
> 1. enc-07'de ve diğer worker'larda `fc-list | grep -i "Noto Sans"` çalıştırıp fontu kontrol edin.
> 2. "Noto Sans Cymru" adını doğrulayın. Bildiğim kadarıyla bu adda standart bir Noto fontu yok; Galce Latin alfabesi kullandığından `ŵ` ve `ŷ` dahil normal Noto Sans yeterli olmalı. Yani sorun eksik kurulum değil, altyazı stilinde veya dil-font eşlemesinde yanlış bir ad olabilir.
> 3. Fontu kurduktan veya adı düzelttikten sonra `tx-58213` işini elle yeniden kuyruğa alın. Denemeleri tükendiği için kendiliğinden yeniden başlaması beklenmez. Font sorunu giderilmeden yeniden denemek büyük olasılıkla aynı hatayı verir.
>
> Loglar 3 Kasım 08:52 civarında bitiyor. İşin sonradan elle yeniden başlatılıp başlatılmadığını bu dosyalardan göremiyorum.

</details>

## Look at inspections-2026-10.json. Which batch had the highest share of defective units in October? If a batch was re-inspected, only the latest revision counts.

**With token-diet** (282 characters, 8 s, $0.075)

> **B-3327** had the highest share: 28 of 400 units defective, or **7.0%** (housing-7, press-4). That is from revision 2, its latest; revision 1 had found only 13.
>
> B-3314 is a close second at 6.84% (54 of 790). I compared all 120 batches in the file using each one's latest revision.

<details>
<summary>Claude Code alone (683 characters, 9 s, $0.074)</summary>

> **Batch B-3327 had the highest share of defective units in October: 7.0%, or 28 of 400 units.** It was made on press-4 (product housing-7). The figure comes from revision 2, its latest inspection; revision 1 had found only 13 defective units (3.25%).
>
> The next closest batches, also by latest revision, were:
>
> | Batch | Defective / units | Share |
> |---|---|---|
> | **B-3327** | 28 / 400 | **7.00%** |
> | B-3314 | 54 / 790 | 6.84% |
> | B-3406 | 27 / 400 | 6.75% |
> | B-3381 | 47 / 700 | 6.71% |
> | B-3368 | 34 / 510 | 6.67% |
>
> I compared all 120 batches in the file and found no duplicate batches or missing values. I used the `defective` count only and did not add `scrapped` units to it.

</details>

## sales.csv dosyasını (sütunlar: date,product,qty,price) okuyup ay bazında toplam ciroyu yazdıran summary.py adında bir script yaz. Bozuk satırları atlasın ama kaç satır atladığını söylesin. Örnek veriyle dene.

**With token-diet** (730 characters, 16 s, $0.090)

> `summary.py` hazır ve örnek veride doğru çalıştı. Klasörde `sales.csv` olmadığı için 13 satırlık `sample_sales.csv` dosyasını oluşturup onunla denedim:
>
> ```
> 2026-01: 58.80
> 2026-02: 76.50
> 2026-03: 14.00
> Atlanan satır: 7
> ```
>
> Kendi dosyan için `python3 summary.py` yeterli; başka bir dosya için yolunu ekle: `python3 summary.py sample_sales.csv`.
>
> - **Bozuk sayılanlar:** geçersiz tarih, sayı olmayan ya da boş adet/fiyat, eksik veya fazla sütun. Tamamen boş satırlar sayıma girmez.
> - **Biçim:** tarih `2026-01-05` gibi, ondalık ayırıcı nokta olmalı. `5,25` gibi virgüllü fiyatlar atlanır.
> - **Eksi adet:** iade sayılır ve cirodan düşülür.
> - **Başlık:** ilk satır tam olarak `date,product,qty,price` değilse script hata verip durur.

<details>
<summary>Claude Code alone (1,233 characters, 18 s, $0.093)</summary>

> `summary.py` hazır. Klasörde `sales.csv` olmadığı için, içine bilerek bozuk satırlar koyduğum `sales_ornek.csv` dosyasını oluşturup onunla denedim:
>
> ```
> 2026-01          121.75
> 2026-02           55.00
> 2026-03          699.80
> Atlanan satır: 6
> ```
>
> Toplamlar ve atlanan satır sayısı örnek veriyle tutuyor. Script, atladığı her satırın numarasını ve nedenini de yazıyor, örneğin `Satır 6 atlandı: geçersiz qty: 'abc'`. Bu ayrıntılar stderr'e gittiği için çıktıyı bir dosyaya yönlendirirseniz özete karışmaz.
>
> **Kullanım**
> - `python3 summary.py`: bulunduğunuz klasördeki `sales.csv` dosyasını okur.
> - `python3 summary.py baska.csv`: belirttiğiniz dosyayı okur.
>
> **Hangi satırlar bozuk sayılıyor?**
> - **Atlananlar:** sütun sayısı yanlış, tarihi veya sayısı geçersiz ya da ürün adı boş olan satırlar.
> - **Sayılmayanlar:** tamamen boş satırlar; bunlar sessizce geçilir.
>
> **Kendi verinizde kontrol edin**
> - **Tarih:** `2026-01-15` biçiminde olmalı. `15.01.2026` gibi tarihler bozuk sayılır.
> - **Ondalık ayırıcı:** nokta olmalı. `5,50` gibi virgüllü fiyatlar atlanır.
> - **Negatif değerler:** iade olabilecekleri için geçerli sayılır ve cirodan düşülür.
>
> Dosyanızın biçimi farklıysa bir iki örnek satır gönderin, script'i ona göre uyarlayayım.

</details>
