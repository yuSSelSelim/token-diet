# 8 everyday requests, both answers

Claude Code with Claude Opus 5.6, first without and then with the plugins installed
the way you would install them. Nothing edited, nothing left out. Together: answers 43% shorter, 28% fewer output tokens, 18% less time, 8% lower cost.
One run each is a demonstration, not a measurement; those are in [BENCHMARKS.md](BENCHMARKS.md). We checked the
code of the bug fix and the refactoring with hidden tests: both versions pass. The read filter had nothing to do: Claude searched the
log and the JSON file with `grep` and Python instead of reading them.

## React'te useEffect neden iki kez çalışıyor?

**With token-diet** (1,090 characters, 5 s, $0.044)

> Büyük ihtimalle `<StrictMode>` yüzünden: React 18+ development'ta her component'i mount → unmount → tekrar mount eder, effect de setup → cleanup → setup çalışır. Amaç eksik cleanup'ları ortaya çıkarmak. Production build'de olmaz.
>
> Doğru çözüm StrictMode'u kapatmak değil, cleanup yazmak:
>
> ```jsx
> useEffect(() => {
>   const ctrl = new AbortController();
>   fetch(url, { signal: ctrl.signal })
>     .then(r => r.json())
>     .then(setData)
>     .catch(e => { if (e.name !== "AbortError") throw e; });
>   return () => ctrl.abort();
> }, [url]);
> ```
>
> Bir kez çalışması gereken işler (ör. POST, satın alma) effect'e değil event handler'a konmalı. `useRef` ile ikinci çalışmayı engellemek genelde sorunu sadece gizler.
>
> Production'da da tekrarlıyorsa olası nedenler:
> - Dependency array yok → her render'da çalışır.
> - Dependency'deki object/array/function her render'da yeniden oluşuyor → referans değişir, effect tekrar çalışır.
> - Effect, kendi dependency'si olan state'i güncelliyor.
> - Component gerçekten yeniden mount oluyor (`key` değişimi, parent'ın koşullu render'ı) veya iki yerde render ediliyor.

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

**With token-diet** (1,149 characters, 4 s, $0.044)

> Use **`git revert`** on a shared branch.
>
> - **`git revert <commit>`** adds a new commit that undoes an earlier one. History stays intact, so teammates just pull as normal.
> - **`git reset <commit>`** moves the branch pointer back, dropping later commits from the branch. If they were already pushed, you'd need a force-push, which diverges everyone else's copy and can wipe out their work or bring the dropped commits back on the next merge.
>
> `reset` modes:
> - `--soft`: keeps changes staged
> - `--mixed` (default): keeps changes, unstaged
> - `--hard`: discards changes. Uncommitted work is **not recoverable**; dropped commits usually are, via `git reflog`.
>
> Use `reset` for local, unpushed commits (squashing, redoing a commit), and `revert` for anything pushed.
>
> Tradeoff: `revert` is safe but leaves extra commits and can conflict if later work touched the same lines; `reset` gives clean history but rewrites it.
>
> Caveats for `revert`:
> - Merge commits need `git revert -m 1 <merge>`, and re-merging that branch later won't bring its changes back unless you revert the revert.
> - It doesn't remove leaked secrets, which stay in history → rotate them.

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

**With token-diet** (1,190 characters, 7 s, $0.049)

> **SQLite kullan.**
>
> **SQLite**
> - Kurulum ve sunucu yok: tek dosya, sıfıra yakın bakım ve RAM.
> - Okuma ağırlıklı blog trafiği için fazlasıyla hızlı, çünkü ağ gecikmesi yok.
> - Full-text search (FTS5) çoğu derlemede hazır gelir.
> - Eksisi: aynı anda tek yazar. Blogda sorun olmaz; WAL modunu aç, okumalar yazmayı beklemez.
>
> **PostgreSQL**
> - Çok sayıda eşzamanlı yazma ve birden fazla uygulama sunucusu.
> - Daha katı tipler, gelişmiş sorgu ve eklentiler (PostGIS, pgvector), kullanıcı/rol yönetimi.
> - Eksisi: ayrı servis; güncelleme, yedek, bellek ve çoğu zaman ek ücret.
>
> **Şu durumlarda PostgreSQL seç:**
> - Hosting'in diski kalıcı değilse (Vercel, Heroku vb.): SQLite dosyası silinir. Alternatif: Turso veya Cloudflare D1.
> - Birden fazla sunucuda çalışacaksa.
> - Platformun zaten ücretsiz, yönetilen PostgreSQL veriyorsa ya da amacın onu öğrenmekse.
>
> **Yedek:** Canlı `.db` dosyasını düz `cp` ile kopyalama, bozuk yedek çıkabilir. `sqlite3 blog.db ".backup yedek.db"` veya Litestream kullan.
>
> ORM kullanırsan ileride PostgreSQL'e geçiş genelde kolay olur. Yazıları yalnızca sen ekliyorsan ve yorum/üyelik yoksa veritabanı hiç gerekmeyebilir: Markdown + static site generator (Hugo, Astro) yeter.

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

**With token-diet** (473 characters, 13 s, $0.073)

> 6/6 test geçiyor; testlere dokunmadım. Düzeltmeler `stats/core.py` içinde:
>
> - `mean`: `len(xs) - 1` yerine `len(xs)` ile bölüyor; `variance` da bununla düzeldi.
> - `median`: çift uzunlukta ortadaki iki değerin ortalamasını alıyor.
> - `mode`: boş listede `None`, eşitlikte en küçük değeri döndürüyor.
>
> `mode` eşitlik hatasını testler kapsamıyor; docstring'e göre düzelttim ve elle doğruladım (`[3,3,1,1,2]` → 1). `pytest` kurulu değildi, testleri `uvx pytest` ile çalıştırdım.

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

**With token-diet** (442 characters, 16 s, $0.083)

> 4/4 tests pass. `pytest` isn't installed here, so I called the test functions directly.
>
> - `_line()`: shared helper for the default, strip, 20-character cut and `-` placeholder.
> - `user_line` / `product_line`: one-line calls passing only their value formatter.
> - `build_report`: single list expression instead of repeated appends.
>
> Old and new output also matched on edge cases: missing, empty and overlong names, `0`, negatives, empty lists.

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

**With token-diet** (1,194 characters, 15 s, $0.115)

> 4\. bölüm (`tx-58213`, `AST-30259`) publish aşamasına hiç ulaşmadı. Galce (`cy`) altyazı videoya gömülürken gereken font bulunamadı ve job park edildi:
>
> - `ingest.log:19`: 08:04:14Z'de `subtitles=cy` ile sorunsuz alındı.
> - probe, audio-normalise ve video-encode `enc-05`'te başarıyla bitti.
> - `workers.log:229`: subtitle-burn `enc-07`'ye geçti → `failed to find "Noto Sans Cymru", no usable fallback`.
> - Üç deneme de aynı worker'da, aynı uyarıyla `exit=1` verdi. 08:10:18Z'de `state=parked retries_exhausted` (`workers.log:261`); sonrasında kayıt yok.
>
> Diğer job'lardaki `"Arial" not found` uyarıları zararsız, çünkü DejaVu Sans'a düşüyorlar. `lease renewal timed out` hataları da bu job'da görülmüyor.
>
> **Çözüm:** Fontu `enc-07`'ye kur, sonra `tx-58213`'ü elle yeniden kuyruğa al. Park edildiği için kendiliğinden devam etmesi beklenmez; font kurulmadan yapılan retry `enc-07`'de yine düşer.
>
> **Loglardan belli olmayan:** Sorun yalnızca `enc-07`'de mi, tüm worker'larda mı? Bu, loglardaki tek `cy` job'ı ve `enc-07` başka hiçbir job'da geçmiyor. Tüm encoder'larda `fc-list | grep -i cymru` ile kontrol et. Hiçbirinde yoksa altyazı stilindeki font adını da doğrula; ad yanlış yazılmış olabilir.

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

**With token-diet** (266 characters, 8 s, $0.075)

> **B-3327**, at **7.0%** defective: 28 of 400 units in revision 2, its latest (revision 1 had 13). It's a housing-7 batch from press-4.
>
> It's a narrow lead: B-3314 is next at 6.84% (54 of 790), then B-3406 at 6.75% (27 of 400). I compared all 120 batches in the file.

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

**With token-diet** (642 characters, 11 s, $0.072)

> `summary.py` hazır; klasörde `sales.csv` olmadığı için 11 satırlık örnek dosya oluşturdum. Sonuç elle hesapla uyuşuyor:
>
> ```
> 2026-01: 39.50
> 2026-02: 245.00
> 2026-03: 0.00
> Atlanan satır: 6
> ```
>
> - Çalıştırma: `python3 summary.py [dosya]` (varsayılan `sales.csv`).
> - Bozuk sayılanlar: geçersiz/boş tarih, sayı olmayan qty/price, `NaN`, boş ürün, eksik/fazla sütun.
> - Boş dosya, eksik sütun ve olmayan dosya da denendi; son ikisi hata mesajı veriyor.
> - Varsayımlar: tarih `YYYY-MM-DD`, qty tam sayı, ondalık ayırıcı nokta. `10,99` gibi fiyatlar bozuk sayılıp atlanır.
> - Negatif qty iade sayılıp cirodan düşülür; tamamen boş satırlar sayıma girmez.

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
