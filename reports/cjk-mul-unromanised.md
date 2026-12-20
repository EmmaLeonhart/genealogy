# The 49 kanji `mul` labels with no Latin route yet

Emma, 2026-12-19: "Kanji in multi-language labels is strictly wrong, and every multi-language
label that exists in kanji needs to go into Latin."

A full census of all 26,688 items in the universe found 88 `mul` labels containing Han
characters, plus 2 in other non-Latin scripts. 39 of them have a Latin form already on the item
or composable from their name items, and those are corrected. 2 had already been fixed by
another editor between our snapshot and this check. These 49 have no Latin form anywhere.

They are cleared rather than left standing, because a kanji `mul` is strictly wrong and a
cleared slot is not. They still need their Latin name.

**Why they are not romanised here, and what would do it.** `scripts/build-cjk-romanisation.py`
is the sanctioned route: it takes readings out of Wikidata's own name items rather than
transliterating, and resolves the culture first from birth place, export provenance and
neighbours, because the same character reads differently in each. It cannot run on this machine:
it needs the Wikidata name-item store (824,358 items, `out/wikidata/store-index.sqlite3`), which
only CI builds.

An ad-hoc lookup was tried in the browser and thrown away, because it got the culture wrong in
exactly the way that script exists to prevent: `国光 広橋` came out "Hirohashi Guoguang", a
Chinese reading on a Japanese name, and `紋 青木` came out "Aoki Mun", a Korean one. Of 79
distinct Han tokens only 34 resolved at all, and `松平` resolved to "Matsudaira clan", a clan
item rather than a name.

So the blocker is named: BLOCKED-ON-EXTERNAL, the Wikidata name-item store, which is a CI build.


## The items

```
qid	mul (kanji)	ja label
wd:Q1036431	孝康章皇后	孝康章皇后
wd:Q1043073	孝慈高皇后	葉赫那拉・孟古
wd:Q1044463	孝淑睿皇后	孝淑睿皇后
wd:Q106206087	阿倍船守	阿倍船守
wd:Q106237458	類子 菅原	菅原類子
wd:Q106447585	藤原基貞娘 (藤原師実室)	藤原基貞娘 (藤原師実室)
wd:Q106460489	藤原公子 (藤原公実の娘)	藤原公子 (藤原公実の娘)
wd:Q11088800	春日大娘皇女	春日大娘皇女
wd:Q111020125	清性院 (松平頼純正室)	清性院 (松平頼純正室)
wd:Q11373076	井上正就	井上正就
wd:Q11400601	教秀 勧修寺	勧修寺教秀
wd:Q11459093	小出吉親	小出吉親
wd:Q11619187	是善 菅原	菅原是善
wd:Q11625195	蘇我倉麻呂	蘇我倉麻呂
wd:Q11659560	難波皇子	難波皇子
wd:Q11665982	奈止麻呂 飛鳥部	飛鳥部奈止麻呂
wd:Q1329792	秀家 宇喜多	宇喜多秀家
wd:Q135658892	鳥居成次の娘 (井上正利の正室)	鳥居成次の娘 (井上正利の正室)
wd:Q141455100	Yosef ben Shlomo ibn ʿAwkal, Nasi, al-Romi	
wd:Q141632121	三千媛 田口	田口三千媛
wd:Q141634581	信子 鳥居小路	信子 鳥居小路
wd:Q141635286	公成室(知光女) 藤原	公成室(知光女) 藤原
wd:Q141635295	孝長 藤原	藤原孝長
wd:Q141635384	今出川	今出川
wd:Q141635467	富察氏	富察氏
wd:Q141635927	未知	
wd:Q141636803	経頼 源	経頼 源
wd:Q141636805	実世 洞院	実世 洞院
wd:Q141636813	通言室 西園寺	通言室 西園寺
wd:Q141636826	昌成	昌成
wd:Q141636827	良門妻 高田	良門妻 高田
wd:Q141636831	実世室 徳大寺	実世室 徳大寺
wd:Q141636832	頼方 藤原	頼方 藤原
wd:Q141636849	？(市川孫左衛門の娘) 市川	？(市川孫左衛門の娘) 市川
wd:Q141636856	錫寶齊篇古	錫寶齊篇古
wd:Q141636873	英常継室 井伊	英常継室 井伊
wd:Q141636888	尚顕室 NN	尚顕室
wd:Q141636896	穆哈圖 鈕祜祿	穆哈圖 鈕祜祿
wd:Q141636909	道明 藤原	道明 藤原
wd:Q141636953	松平康道室 五島	松平康道室 五島
wd:Q141636968	輝資 日野	輝資 日野
wd:Q141636975	爾噶尼 葉赫納喇	爾噶尼 葉赫納喇
wd:Q141636982	康任正室 松平	康任正室 松平
wd:Q141637075	重泰正室 水野	重泰正室 水野
wd:Q141637131	顯 富察	顯 富察
wd:Q141637148	重寛正室 亀井	重寛正室 亀井
wd:Q141638436	康納 松平	康納 松平
wd:Q141638630	時望 平	時望 平
wd:Q141638646	兼輔 藤原	兼輔 藤原
wd:Q141638673	善基 橘	善基 橘
wd:Q141638685	基嗣室 NN	基嗣室
wd:Q141638695	琭 烏雅	琭 烏雅
wd:Q141638722	稲目 蘇我	稲目 蘇我
wd:Q141640429	広景 朝倉	広景 朝倉
wd:Q141640430	房長 前田	房長 前田
wd:Q141640432	康雄 松平	康雄 松平
wd:Q141640449	忠直 水野	忠直 水野
wd:Q141640459	惟範 平	惟範 平
wd:Q141640470	直泰養女 一柳	直泰養女 一柳
wd:Q141640496	良縁 織田	良縁 織田
wd:Q141640522	国光室 高倉	国光室 高倉
wd:Q141640529	武 烏雅	武 烏雅
wd:Q141640570	盛道 五島	盛道 五島
wd:Q141640603	忠直正室 鍋島	忠直正室 鍋島
wd:Q141640607	時明 藤原	時明 藤原
wd:Q141640613	勝久 織田	勝久 織田
wd:Q141640617	高麗 蘇我	高麗 蘇我
wd:Q141640626	爾克明噶圖 葉赫納喇	爾克明噶圖 葉赫納喇
wd:Q141640627	成次 鳥居	成次 鳥居
wd:Q141640633	紋 青木	紋 青木
wd:Q141640636	元命 藤原	元命 藤原
wd:Q141640654	保蔭 藤原	保蔭 藤原
wd:Q141640658	孫左衛門 市川	孫左衛門 市川
wd:Q141640660	秀久室 生駒	秀久室 生駒
wd:Q141640667	為義 生駒	為義 生駒
wd:Q141640672	秀久 土田	秀久 土田
wd:Q141640673	国光 広橋	国光 広橋
wd:Q141640674	靈阿巴顏 鈕祜祿 二	靈阿巴顏 鈕祜祿 二
wd:Q141640727	茲政 亀井	茲政 亀井
wd:Q141649704	康義 松平	康義 松平
wd:Q141649714	英発正室 松平	英発正室 松平
wd:Q141651217	藤原仲保	藤原仲保
wd:Q141672860	大庭景親娘	大庭景親娘
wd:Q14269031	和子 源	源和子
wd:Q30937834	良虞	百済王郎虞
wd:Q4730963	ʿĀʾiša	アーイシャ
wd:Q6993673	松平頼純	松平頼純
wd:Q8515466	板倉重寛	板倉重寛
wd:Q91089384	中臣可多能祜	中臣可多能祜
wd:Q97342104	春日老女子	春日老女子
```
