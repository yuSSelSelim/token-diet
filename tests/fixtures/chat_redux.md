Zustand.

Orta boy + tek geliştirici → Zustand. Az boilerplate (store = tek fonksiyon, action/reducer/provider yok), küçük bundle, hooks ile direkt kullanım, selector'larla gereksiz re-render'dan kaçınırsın. Persist için `persist` middleware + AsyncStorage yeterli.

Redux (Redux Toolkit) ne zaman: büyük ekip, katı yapı/konvansiyon lazım, karmaşık async akışlar (RTK Query, listener middleware), time-travel debugging, çok sayıda ortak state. Tradeoff: daha fazla kod/öğrenme eğrisi, karşılığında öngörülebilirlik ve güçlü tooling.

Not: server verisi (API cache) için ikisinden bağımsız TanStack Query düşün; Zustand'a sadece client state koy.

Zustand'da yapı disiplini sende: store'ları feature bazlı böl, tek dev store yapma.
