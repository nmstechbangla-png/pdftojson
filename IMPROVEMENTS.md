# Improvements (Dec 2026)

## যুক্তাক্ষর ও লেগেসি ফন্ট হ্যান্ডলিং উন্নতি

### 1. Expanded GLYPH_MAP
- Real EC voter-list PDF থেকে আহরিত গ্লিফ ম্যাপ বাড়ানো হয়েছে
- Multi-character compound glyphs সাপোর্ট (যেমন `ƣŝ` → `কৃষ্ণ`)
- map_glyphs() এখন longest-match-first করে

### 2. Post-correction layer
- normalize_text()-এর পরে common name/profession/address fix
- OCR ও text-layer উভয় পাথে কাজ করে

### 3. Tested on real data
- Male list (1130 voters) → 100% text-layer extraction
- Female list (1013 voters) → 100% text-layer extraction
- জেলা: নোয়াখালী, উপজেলা: বেগমগঞ্জ, ইউনিয়ন: রাজগঞ্জ

### Key fixed conjuncts
ব্দ, দ্দ, ত্ত, জ্জ, ম্ম, ন্ন, ল্ল, ন্ত, ন্দ, ন্দ্র, স্ত, স্ত্র, প্র, ব্র, ত্র, ক্ষ, জ্ঞ, ঞ্জ, ঞ্চ, ঙ্গ, ষ্ণ, ক্ত, শ্র, etc.

### Remaining minor issues
- কিছু নামে এখনও slight variation থাকতে পারে (বিভিন্ন PDF ফন্ট ভার্সনের জন্য)
- নতুন গ্লিফ পেলে GLYPH_MAP ও POST_CORRECTIONS-এ যোগ করুন
