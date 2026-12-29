const drawings={
  pen:"M15 4l5 5m-4-6 5 5L8 21l-5 1 1-5L17 4zM4 17l4 4",
  grid:"M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  play:"M8 5v14l11-7z",
  pause:"M8 5v14M16 5v14",
  book:"M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  download:"M4 16v4h16v-4M12 3v12m-5-5 5 5 5-5",
  upload:"M4 16v4h16v-4M12 15V3m-5 5 5-5 5 5",
  add:"M12 4v16M4 12h16",minus:"M4 12h16",left:"M15 6l-6 6 6 6",right:"M9 6l6 6-6 6",
  split:"M12 2v20M8 5H3v14h5M16 5h5v14h-5",
  focus:"M3 9V4h5M16 4h5v5M21 15v5h-5M8 20H3v-5M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  fit:"M4 9h5V4m6 0v5h5M4 15h5v5m6 0v-5h5",
  full:"M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5",
  stack:"M12 3l10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5",
  reset:"M3 5v5h5M3 10a9 9 0 1 1 1 7",
  gradient:"M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M12 3v18m3-16v14m3-12v10",
  sun:"M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5",
  palette:"M12 3C2 3-1 16 8 20c2 1 5 2 6 0s-2-4 0-5 6 1 7-3c1-5-4-9-9-9M7 12v.3M10 8v.3M15 8v.3",
  drop:"M12 3C9 7 5 11 5 14a7 7 0 0 0 14 0c0-3-4-7-7-11zM9 14q0 3 3 3",
  close:"M6 6l12 12M18 6 6 18",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
  image:"M3 4h18v16H3zM3 18l5-6 4 4 4-5 5 6M10 9a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
  sliders:"M3 6h2m4 0h12M3 12h11m4 0h3M3 18h4m4 0h10M5 6a2 2 0 1 1 4 0 2 2 0 1 1-4 0M14 12a2 2 0 1 1 4 0 2 2 0 1 1-4 0M7 18a2 2 0 1 1 4 0 2 2 0 1 1-4 0",
  lock:"M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3M12 14v3",
  file:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h4",
  eye:"M2 12Q12-2 22 12 12 26 2 12zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  closed:"M3 3l18 18M5 8l-3 4q7 10 15 6M9 5q7-2 13 7l-3 4"
};
export function icon(id){
  return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="'+(id==="play"?"currentColor":"none")+'" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+drawings[id]+'"/></svg>';
}
document.querySelectorAll("[data-icon]").forEach(el=>el.outerHTML=icon(el.dataset.icon));
