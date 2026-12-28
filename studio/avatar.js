"use strict";
// A small layered vector portrait. Every feature is drawn locally.
function drawAvatar(host, p) {
  const id = host.id;
  for (const k of ["skin", "hair", "eyes", "cloth"]) host.style.setProperty("--" + k, p[k]);
  const u = (k) => "url(#" + id + "-" + k + ")";
  const eye = (flip) => `<g transform="${flip ? "translate(420 0) scale(-1 1)" : ""}">
 <path d="M122 192 Q147 173 182 193 Q145 182 122 192" fill="var(--hair)"/>
 <path d="M126 204 Q150 189 183 209 Q150 200 126 204" fill="#803352" opacity=".38"/>
 <g class="blink">
 <path d="M125 214C146 202 170 207 182 221Q158 243 133 225Z" fill="#fff4f4"/>
 <g class="pupils"><ellipse cx="157" cy="218" rx="14" ry="14.8" fill="#33182d"/><ellipse cx="157" cy="218" rx="12" ry="13.5" fill="${u("eye")}"/><ellipse cx="157" cy="216" rx="6" ry="9" fill="#2d1533"/>
 <circle cx="151" cy="212" r="4.4" fill="#fff"/><circle cx="163" cy="224" r="2.3" fill="#fff7dd"/><path d="M151 227q5 5 11 0" fill="none" stroke="#ffdbdc" stroke-width="1.5"/></g>
 <path d="M115 204L127 209L123 200L134 208Q163 198 184 222Q157 202 131 218L137 227Q126 220 115 204" fill="#251326"/>
 <path d="M133 229Q151 242 174 228M132 229l-4 3" fill="none" stroke="#762946" stroke-width="1.2"/>
 </g><ellipse cx="143" cy="240" rx="37" ry="22" fill="${u("blush")}"/></g>`;
  const stars = Array.from(
    { length: 39 },
    (_, i) =>
      `<circle cx="${(i * 87 + 33) % 420}" cy="${(i * i * 47 + 55) % 500}" r="${0.5 + (i % 4) * 0.42}" opacity="${0.25 + (i % 6) * 0.1}" fill="#ffe8cc"/>`,
  ).join("");
  host.innerHTML = `<svg viewBox="0 0 420 520" preserveAspectRatio="xMidYMid slice" aria-label="Animated illustrated portrait" role="img">
 <defs>
 <linearGradient id="${id}-night" x2=".85" y2="1"><stop stop-color="#32235c"/><stop offset=".6" stop-color="#741a4a"/><stop offset="1" stop-color="#1d1125"/></linearGradient>
 <linearGradient id="${id}-silk" x2=".64" y2="1"><stop stop-color="#b35982"/><stop offset=".32" stop-color="var(--hair)"/><stop offset=".8" stop-color="var(--hair)"/><stop offset="1" stop-color="#190e28"/></linearGradient>
 <linearGradient id="${id}-silk2" x2=".15" y2="1"><stop stop-color="var(--hair)"/><stop offset=".35" stop-color="#952f67"/><stop offset=".53" stop-color="var(--hair)"/><stop offset="1" stop-color="#180f28"/></linearGradient>
 <linearGradient id="${id}-eye" x2="0" y2="1"><stop stop-color="#33192b"/><stop offset=".64" stop-color="var(--eyes)"/><stop offset="1" stop-color="#fff3c0"/></linearGradient>
 <radialGradient id="${id}-blush"><stop stop-color="#ee365e" stop-opacity=".4"/><stop offset="1" stop-color="#ff4350" stop-opacity="0"/></radialGradient>
 <linearGradient id="${id}-shine" x2="0" y2="1"><stop stop-color="#ffd9ae"/><stop offset="1" stop-color="#ef658a" stop-opacity="0"/></linearGradient>
 <linearGradient id="${id}-shade"><stop stop-color="#190d28" stop-opacity="0"/><stop offset="1" stop-color="#180719" stop-opacity=".64"/></linearGradient>
 </defs>
 <rect width="420" height="520" fill="${u("night")}"/>
 <circle cx="231" cy="211" r="182" fill="none" stroke="#f9b29d" opacity=".38"/>
 <circle cx="231" cy="211" r="168" fill="none" stroke="#f9b29d" opacity=".18"/>
 <path d="M349 55 A48 48 0 1 0 386 119 A53 53 0 0 1 349 55" fill="${u("shine")}"/>${stars}
 <g class="breath">
 <g class="tilt">
 <path d="${p.cut === "bob" ? "M60 295Q43 32 204 44Q365 26 359 291Q346 366 297 365L322 343Q219 405 72 342L98 343Z" : "M28 493C94 421 11 339 47 260C66 201 15 73 165 45C250 4 374 82 359 203C352 282 412 294 374 385Q360 428 426 474L352 530L47 534Z"}" fill="${u("silk2")}" stroke="#fa83a3" stroke-width="1.6"/>
 <path d="M169 267L167 339Q160 353 76 373L34 510H395L348 370Q253 353 253 333L252 265" fill="var(--skin)"/>
 <path d="M166 287L166 329Q203 376 252 305L251 276Z" fill="#933651" opacity=".45"/>
 <path d="M133 366Q164 366 199 389M283 364Q256 364 221 389" fill="none" stroke="#c06361" stroke-width="3"/>
 <path d="M111 369L128 363Q208 499 292 365L305 370L346 520H82Z" fill="#25182e"/>
 <path d="M19 525Q12 390 71 369L148 348L119 384L182 526H0M404 524Q417 390 347 370L274 349L304 389L237 526Z" fill="var(--cloth)" stroke="#ec7397" stroke-width="1.6"/>
 <path d="M78 364L151 349L122 384L183 524L73 426L89 409L59 404ZM354 372L273 348L301 385L239 520L357 423L331 416L371 398Z" fill="${u("shade")}"/>
 <path d="M145 351Q202 388 269 349" stroke="#42233e" stroke-width="8" fill="none"/><path d="M200 368l9-6 9 6-9 12Z" fill="#ffd48e"/>
 <path d="M106 207Q74 185 92 240Q100 261 120 257M314 207Q346 185 327 240Q317 261 299 256" fill="var(--skin)" stroke="#b45c68" stroke-width="3"/>
 <path d="M101 174Q110 71 209 65Q316 72 319 176L301 248Q294 284 222 322Q211 328 200 322Q124 282 118 248Z" fill="var(--skin)" stroke="#8b4655" stroke-width="1.5"/>
 <path d="M103 166L131 248Q144 283 214 324Q144 291 121 262Z" fill="#a54867" opacity=".33"/>
 ${eye(false)}${eye(true)}
 <path d="M210 236L204 256L214 252" fill="#ab5660" opacity=".45"/><path d="M201 254L206 255" stroke="#fff0d9" stroke-width="2" stroke-linecap="round"/>
 <g class="mouth"><path d="M185 277Q199 272 207 275Q216 270 237 275Q210 303 185 277Z" fill="#bd5366"/><path d="M183 276Q211 284 239 274Q211 291 183 276" fill="#742843"/><path d="M204 287l10-1" stroke="#ffc6b9" stroke-width="2.4" stroke-linecap="round"/></g>
 <circle cx="284" cy="248" r="1.8" fill="#5a2f42"/>
 <g fill="${u("silk")}" stroke="#36112b" stroke-width="1.5">
 <path d="M224 71Q237 149 135 178Q103 211 119 290Q76 225 86 155Q108 36 224 71"/>
 <path d="M233 68Q191 34 127 59C32 95 81 232 63 275Q30 332 53 403Q33 313 96 276C122 235 65 182 145 124Q194 105 233 68"/>
 <path d="M222 68Q310 13 352 131Q364 181 337 254Q310 313 362 395Q302 358 297 283Q297 241 309 203Q241 191 222 68"/>
 <path d="M212 61C194 153 247 201 301 204Q261 176 261 124Q287 212 333 213C264 158 327 69 212 61"/>
 <path d="M194 72Q197 161 139 195Q203 176 212 119Q205 176 168 197Q245 168 225 68"/>
 </g>
 <g fill="none" stroke="#e392bd" stroke-width="1.6" opacity=".5"><path d="M73 240Q47 61 189 56M344 202Q373 94 276 60M98 312Q56 355 85 400M245 85Q214 138 274 181M117 190Q163 141 168 122M330 257Q303 337 369 378"/></g>
 <path d="M89 153Q98 117 136 100L126 117L152 111L108 142L111 130ZM283 96Q326 99 335 135L309 114L312 127Z" fill="#f9a6ca" opacity=".21"/>
 <g fill="#f8ca88" stroke="#f8ca88"><path d="M309 251v36M104 252v34"/><path d="M311 282a10 10 0 1 0 6 15a10 10 0 0 1-6-15M104 279a10 10 0 1 0 7 15a10 10 0 0 1-7-15"/><circle cx="309" cy="252" r="3"/><circle cx="104" cy="252" r="3"/></g>
 </g></g></svg>`;
}
