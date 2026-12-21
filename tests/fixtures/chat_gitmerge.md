İkisi de branch'leri birleştirir; fark history'de.

**merge**: Yeni bir merge commit oluşturur, iki branch'in history'sini olduğu gibi korur → history non-linear, ama commit'ler değişmez. Güvenli.

**rebase**: Senin commit'lerini hedef branch'in ucuna yeniden oynatır → commit'ler yeniden yazılır (yeni hash), history linear ve temiz. Tradeoff: history'yi değiştirir, conflict'leri commit commit çözersin.

**Merge kullan:**
- Branch paylaşılıyorsa (main, develop, başkasının da çalıştığı branch)
- PR'ı main'e birleştirirken, "ne zaman/nereden geldi" bilgisi kalsın istiyorsan
- Emin değilsen (daha güvenli)

**Rebase kullan:**
- Henüz push etmediğin veya sadece senin olan feature branch'i main'in son haline güncellemek için (`git rebase main`)
- PR öncesi commit'leri temizlemek için (`git rebase -i`: squash, reword)

**Altın kural:** Başkalarının kullandığı (push edilmiş, paylaşılan) branch'te asla rebase yapma. Zorunlu `git push --force` gerekir ve ekip arkadaşlarının history'sini bozar. Rebase sonrası kendi branch'ine push gerekiyorsa `--force-with-lease` kullan.

Pratik akış: feature branch'te `rebase main` ile güncel kal → main'e `merge` (veya squash merge) ile birleştir.
