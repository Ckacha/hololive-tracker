// check how dex does japanese/indonesian search normalization

export function normalize(text: string): string {
  return text
    .normalize('NFKC')
    .toLowerCase()
    .replace(/[ァ-ヶ]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0x60))
    .replace(/[\s・·.,'’"\-_()（）「」]/g, '');
}

export const JAPANESE_NAMES: Record<string, string[]> = {
  'AZKi': ['あずき'],
  'Hoshimachi Suisei': ['星街すいせい'],
  'Akai Haato (Sub)': ['赤井はあと', 'はあちゃま'],
  'Takanashi Kiara': ['小鳥遊キアラ'],
  'Takanashi Kiara SubCh.': ['小鳥遊キアラ'],
  'Mori Calliope': ['森カリオペ'],
  "Ninomae Ina'nis": ['一伊那尓栖', 'いなにす'],
  'IRyS': ['アイリス'],
  'Ouro Kronii': ['オーロ・クロニー'],
  'Hakos Baelz': ['ハコス・ベールズ'],
  'Shiori Novella': ['シオリ・ノヴェラ'],
  'Koseki Bijou': ['古石ビジュー'],
  'Nerissa Ravencroft': ['ネリッサ・レイヴンクロフト'],
  'Fuwawa & Mococo Abyssgard': ['フワワ・アビスガード', 'モココ・アビスガード', 'フワモコ'],
  'Elizabeth Rose Bloodflame': ['エリザベス・ローズ・ブラッドフレイム'],
  'Gigi Murin': ['ジジ・ムリン'],
  'Cecilia Immergreen': ['セシリア・イマーグリーン'],
  'Raora Panthera': ['ラオーラ・パンテーラ'],
  'Ayunda Risu': ['アユンダ・リス'],
  'Moona Hoshinova': ['ムーナ・ホシノヴァ'],
  'Airani Iofifteen': ['アイラニ・イオフィフティーン'],
  'Kureiji Ollie': ['クレイジー・オリー'],
  'Anya Melfissa': ['アーニャ・メルフィッサ'],
  'Pavolia Reine': ['パヴォリア・レイネ'],
  'Vestia Zeta': ['ベスティア・ゼータ'],
  'Kaela Kovalskia': ['カエラ・コヴァルスキア'],
  'Kobo Kanaeru': ['こぼ・かなえる'],
};

export function searchText(parts: string[]): string {
  return parts.map(normalize).join(' ');
}
