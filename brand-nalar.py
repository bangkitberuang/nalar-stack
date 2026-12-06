#!/usr/bin/env python3
"""Apply full NALAR branding (official logo PNG, wordmarks, favicon, PWA manifest, UI text)."""

import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

CLIENT_DIR = "/opt/nalar/client"
LOGO_SRC = "/opt/nalar/assets/nalar-logo.png"


def install_logo_assets():
    if not os.path.exists(LOGO_SRC):
        raise FileNotFoundError(f"Official NALAR logo not found at {LOGO_SRC}")

    targets = [
        "nalar-logo.png",
        "apple-touch-icon.png",
        "icon-192x192.png",
        "icon-512x512.png",
        "favicon-32x32.png",
        "favicon-16x16.png",
        "favicon.ico",
    ]
    for name in targets:
        shutil.copyfile(LOGO_SRC, os.path.join(CLIENT_DIR, name))
    print(f"[brand] Installed official NALAR logo across {len(targets)} icon files")


def patch_index_html():
    path = os.path.join(CLIENT_DIR, "index.html")
    with open(path, "r", encoding="utf-8") as f:
        html = f.read()

    html = re.sub(r"<title>[^<]*</title>", "<title>NALAR — AI Coding Harness</title>", html)
    html = html.replace("T3 Code", "NALAR")
    html = html.replace(
        '<link rel="icon" href="/favicon.ico" sizes="48x48" />',
        '<link rel="icon" type="image/png" href="/nalar-logo.png" />',
    )
    html = html.replace(
        '<img id="boot-shell-logo" src="/apple-touch-icon.png" alt="NALAR" />',
        '<img id="boot-shell-logo" src="/nalar-logo.png" alt="NALAR" />',
    )

    css_files = sorted(glob.glob(os.path.join(CLIENT_DIR, "assets", "main-*.css")))
    if css_files:
        css_href = f"/assets/{os.path.basename(css_files[0])}"
        css_tag = f'<link rel="stylesheet" crossorigin href="{css_href}" />'
        if css_href not in html:
            html = re.sub(
                r'(<script\s+type="module"\s+crossorigin\s+src="/assets/index-[^"]+"></script>)',
                f"{css_tag}\n    \\1",
                html,
                count=1,
            )

    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"[brand] Patched {path}")


def patch_manifest():
    path = os.path.join(CLIENT_DIR, "manifest.webmanifest")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    data["name"] = "NALAR"
    data["short_name"] = "NALAR"
    data["description"] = "NALAR AI Coding Harness"
    data["icons"] = [
        {"src": "/nalar-logo.png", "sizes": "500x500", "type": "image/png", "purpose": "any"},
        {"src": "/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
        {"src": "/icon-192x192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512x512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
    ]

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    print(f"[brand] Patched {path}")


def patch_js_assets():
    patched_files = 0
    for path in sorted(glob.glob(os.path.join(CLIENT_DIR, "assets", "*.js"))):
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            src = f.read()

        updated = src

        # 1. Replace main header T3 SVG + "Code" wordmark with larger (+70%) official green NALAR logo + "NALAR"
        updated = re.sub(
            r'\(0,Z\.jsx\)\(yv,\{"aria-label":`T3`,className:`h-\[1cap\] w-auto shrink-0`\}\)',
            '(0,Z.jsx)(`img`,{src:`/nalar-logo.png`,alt:`NALAR`,className:`h-7 w-7 shrink-0 object-contain`})',
            updated,
        )
        updated = updated.replace(
            'src:`/nalar-logo.png`,alt:`NALAR`,className:`h-4 w-4 shrink-0 object-contain`',
            'src:`/nalar-logo.png`,alt:`NALAR`,className:`h-7 w-7 shrink-0 object-contain`',
        )
        updated = updated.replace(
            'className:`inline-flex min-w-0 items-baseline gap-1 text-sm font-medium tracking-tight`,children:[r,(0,Z.jsx)(`span`,{className:a,children:`Code`})]',
            'className:`inline-flex min-w-0 items-center gap-2 text-2xl font-semibold tracking-tight`,children:[r,(0,Z.jsx)(`span`,{className:a,children:`NALAR`})]',
        )
        updated = updated.replace(
            'className:`inline-flex min-w-0 items-center gap-1.5 text-sm font-semibold tracking-tight`,children:[r,(0,Z.jsx)(`span`,{className:a,children:`NALAR`})]',
            'className:`inline-flex min-w-0 items-center gap-2 text-2xl font-semibold tracking-tight`,children:[r,(0,Z.jsx)(`span`,{className:a,children:`NALAR`})]',
        )
        updated = re.sub(
            r'(ml-\[var\(--workspace-titlebar-content-left\)\] hidden )h-7( w-fit min-w-0 shrink-0 items-center overflow-hidden rounded-md outline-hidden ring-ring focus-visible:ring-2 focus-visible:ring-inset md:flex`,r\),t\[0\]=r,t\[1\]=i\);let a;t\[2\]===n\?a=t\[3\]:\(a=\(0,Z\.jsx\)\(hB,\{onBackdrop:n\}\))',
            r'\1h-9\2',
            updated,
        )
        # Also handle fresh (unpatched) T3 bundle where NALAR home was still T3 home before step 3
        updated = updated.replace(
            'ml-[var(--workspace-titlebar-content-left)] hidden h-7 w-fit min-w-0 shrink-0 items-center overflow-hidden rounded-md outline-hidden ring-ring focus-visible:ring-2 focus-visible:ring-inset md:flex',
            'ml-[var(--workspace-titlebar-content-left)] hidden h-9 w-fit min-w-0 shrink-0 items-center overflow-hidden rounded-md outline-hidden ring-ring focus-visible:ring-2 focus-visible:ring-inset md:flex',
        )

        # 2. Replace standalone (/pair) T3 SVG + "Code" wordmark with official green NALAR logo + "NALAR"
        updated = re.sub(
            r'className:`flex items-baseline gap-1\.5`,role:`img`,"aria-label":`T3 Code`,children:\[\(0,i\.jsx\)\(a,\{[^}]+\}\),\(0,i\.jsx\)\(`span`,\{className:`text-lg font-medium tracking-tight`,children:`Code`\}\)\]',
            'className:`flex items-center gap-2.5`,role:`img`,"aria-label":`NALAR`,children:[(0,i.jsx)(`img`,{src:`/nalar-logo.png`,alt:`NALAR`,className:`h-8 w-8 shrink-0 object-contain`}),(0,i.jsx)(`span`,{className:`text-2xl font-semibold tracking-tight text-foreground`,children:`NALAR`})]',
            updated,
        )
        updated = updated.replace(
            'className:`flex items-center gap-2`,role:`img`,"aria-label":`NALAR`,children:[(0,i.jsx)(`img`,{src:`/nalar-logo.png`,alt:`NALAR`,className:`h-6 w-6 shrink-0 object-contain`}),(0,i.jsx)(`span`,{className:`text-lg font-semibold tracking-tight text-foreground`,children:`NALAR`})]',
            'className:`flex items-center gap-2.5`,role:`img`,"aria-label":`NALAR`,children:[(0,i.jsx)(`img`,{src:`/nalar-logo.png`,alt:`NALAR`,className:`h-8 w-8 shrink-0 object-contain`}),(0,i.jsx)(`span`,{className:`text-2xl font-semibold tracking-tight text-foreground`,children:`NALAR`})]',
        )

        # 3. Replace any remaining aria-label:`T3` and all visible "T3 Code" display strings -> "NALAR"
        updated = updated.replace('"aria-label":`T3`', '"aria-label":`NALAR`')
        updated = updated.replace("T3 Code", "NALAR")

        # 4. Batch Vite modulepreload bursts (16 per wave + retry) AND skip any module already packed in nalar-boot-core
        vite_burst_target = (
            'r=o(t.map(t=>{t=A(t,n);let r=s(t),i=M(r);return N(j,r.href,()=>{if(e===void 0){e={all:new Set,styles:new Set};'
            'let t=document.getElementsByTagName(`link`);for(let n=t.length-1;n>=0;n--){let r=t[n];e.all.add(r.href),r.rel===`stylesheet`&&e.styles.add(r.href)}}'
            'if((i?e.styles:e.all).has(r.href))return;let t=document.createElement(`link`);if(t.rel=i?`stylesheet`:k,i||(t.as=`script`),t.crossOrigin=``,t.href=r.href,'
            'a&&t.setAttribute(`nonce`,a),document.head.appendChild(t),i)return new Promise((e,n)=>{t.addEventListener(`load`,e),t.addEventListener(`error`,()=>n(Error(`Unable to preload CSS for ${r}`)))})})}).filter(e=>e!==void 0))'
        )
        vite_batched_prev = (
            'r=(async()=>{if(e===void 0){e={all:new Set,styles:new Set};let l=document.getElementsByTagName(`link`);'
            'for(let c=l.length-1;c>=0;c--){let u=l[c];e.all.add(u.href),u.rel===`stylesheet`&&e.styles.add(u.href)}}'
            'let B=t.length>24?16:t.length,R=[];for(let S=0;S<t.length;S+=B){let E=await o(t.slice(S,S+B).map(t=>{t=A(t,n);let r=s(t),i=M(r);'
            'return N(j,r.href,()=>{if((i?e.styles:e.all).has(r.href))return;let l=(attempt=0)=>{let c=document.createElement(`link`);'
            'return c.rel=i?`stylesheet`:k,i||(c.as=`script`),c.crossOrigin=``,c.href=r.href,a&&c.setAttribute(`nonce`,a),'
            'new Promise((res,rej)=>{c.addEventListener(`load`,res),c.addEventListener(`error`,()=>{if(attempt<1){c.remove();setTimeout(()=>l(attempt+1).then(res,rej),120);return}'
            'i?rej(Error(`Unable to preload CSS for ${r}`)):res()}),document.head.appendChild(c)})};return l(0)})}).filter(e=>e!==void 0));R.push(...E)}return R})()'
        )
        vite_batched_prev_v2 = (
            'r=(async()=>{if(e===void 0){e={all:new Set,styles:new Set};let l=document.getElementsByTagName(`link`);'
            'for(let c=l.length-1;c>=0;c--){let u=l[c];e.all.add(u.href),u.rel===`stylesheet`&&e.styles.add(u.href)}}'
            'let B=t.length>24?16:t.length,R=[];for(let S=0;S<t.length;S+=B){let E=await o(t.slice(S,S+B).map(t=>{t=A(t,n);let r=s(t),i=M(r);'
            'return N(j,r.href,()=>{if((i?e.styles:e.all).has(r.href)||(window.__NALAR_BUNDLED__&&window.__NALAR_BUNDLED__.has(r.pathname)))return;'
            'let l=(attempt=0)=>{let c=document.createElement(`link`);'
            'return c.rel=i?`stylesheet`:k,i||(c.as=`script`),c.crossOrigin=``,c.href=r.href,a&&c.setAttribute(`nonce`,a),'
            'new Promise((res,rej)=>{c.addEventListener(`load`,res),c.addEventListener(`error`,()=>{if(attempt<1){c.remove();setTimeout(()=>l(attempt+1).then(res,rej),120);return}'
            'i?rej(Error(`Unable to preload CSS for ${r}`)):res()}),document.head.appendChild(c)})};return l(0)})}).filter(e=>e!==void 0));R.push(...E)}return R})()'
        )
        vite_batched_replacement = (
            'r=(async()=>{if(e===void 0){e={all:new Set,styles:new Set};let l=document.getElementsByTagName(`link`);'
            'for(let c=l.length-1;c>=0;c--){let u=l[c];e.all.add(u.href),u.rel===`stylesheet`&&e.styles.add(u.href)}}'
            'let B=t.length>24?16:t.length,R=[];for(let S=0;S<t.length;S+=B){let E=await o(t.slice(S,S+B).map(t=>{t=A(t,n);if(window.__NALAR_BUNDLED__&&window.__NALAR_BUNDLED__.has(t))return;'
            'let r=s(t),i=M(r);return N(j,r.href,()=>{if((i?e.styles:e.all).has(r.href))return;'
            'let l=(attempt=0)=>{let c=document.createElement(`link`);'
            'return c.rel=i?`stylesheet`:k,i||(c.as=`script`),c.crossOrigin=``,c.href=r.href,a&&c.setAttribute(`nonce`,a),'
            'new Promise((res,rej)=>{c.addEventListener(`load`,res),c.addEventListener(`error`,()=>{if(attempt<1){c.remove();setTimeout(()=>l(attempt+1).then(res,rej),120);return}'
            'i?rej(Error(`Unable to preload CSS for ${r}`)):res()}),document.head.appendChild(c)})};return l(0)})}).filter(e=>e!==void 0));R.push(...E)}return R})()'
        )
        if vite_burst_target in updated:
            updated = updated.replace(vite_burst_target, vite_batched_replacement, 1)
        elif vite_batched_prev in updated:
            updated = updated.replace(vite_batched_prev, vite_batched_replacement, 1)
        elif vite_batched_prev_v2 in updated:
            updated = updated.replace(vite_batched_prev_v2, vite_batched_replacement, 1)

        if updated != src:
            with open(path, "w", encoding="utf-8") as f:
                f.write(updated)
            patched_files += 1

    print(f"[brand] Patched {patched_files} JS asset files with official NALAR logo & branding")


def find_esbuild_package():
    """Find an esbuild Node package directory for bundling boot dependencies."""
    candidates = []
    which_esbuild = shutil.which("esbuild")
    if which_esbuild:
        candidates.append(os.path.dirname(os.path.dirname(os.path.realpath(which_esbuild))))
    try:
        npm_root = subprocess.check_output(["npm", "root", "-g"], text=True, stderr=subprocess.DEVNULL).strip()
        if npm_root:
            candidates.append(os.path.join(npm_root, "esbuild"))
    except Exception:
        pass
    candidates.extend(sorted(glob.glob("/workspace/*/node_modules/esbuild")))
    candidates.extend(sorted(glob.glob("/workspace/*/*/node_modules/esbuild")))
    for pkg in candidates:
        if os.path.isdir(pkg) and os.path.exists(os.path.join(pkg, "lib", "main.js")):
            return pkg
    return None


def _parse_trailing_exports(js_text):
    """Extract export destructuring/re-export lists from a Vite/Rolldown ESM chunk."""
    m = re.search(r"export\s*\{([^}]*)\}\s*;?\s*(?://# sourceMappingURL=.*)?$", js_text)
    if not m:
        return None
    destruct = []
    reexports = []
    for idx, item in enumerate(s.strip() for s in m.group(1).split(",") if s.strip()):
        parts = re.split(r"\s+as\s+", item, maxsplit=1)
        exp_name = (parts[1] if len(parts) == 2 else parts[0]).strip()
        local = f"_{idx}"
        if re.match(r"^[A-Za-z_$][A-Za-z0-9_$]*$", exp_name) and exp_name != "default":
            destruct.append(f"{exp_name}:{local}")
            reexports.append(f"{local} as {exp_name}")
        else:
            quoted = exp_name if exp_name.startswith('"') else json.dumps(exp_name)
            destruct.append(f"{quoted}:{local}")
            reexports.append(f"{local} as {quoted}")
    return destruct, reexports


def _import_spec_to_destruct(spec_inside_braces):
    """Convert ESM named import list `{a as b, c}` into JS object destructuring `{a:b,c}`."""
    out = []
    for raw in spec_inside_braces.split(","):
        item = raw.strip()
        if not item:
            continue
        parts = re.split(r"\s+as\s+", item, maxsplit=1)
        if len(parts) == 2:
            out.append(f"{parts[0].strip()}:{parts[1].strip()}")
        else:
            out.append(parts[0].strip())
    return ",".join(out)


def _rewrite_lazy_chunk_header(js_text, boot_index_map, bundle_href):
    """Replace static boot imports in a lazy chunk's leading header with a single bundle import."""
    m_map = re.match(r"^(const __vite__mapDeps=.*?=>i\.map\(i=>d\[i\]\);\s*)", js_text, re.S)
    prefix = m_map.group(1) if m_map else ""
    pos = m_map.end() if m_map else 0

    kept_imports = []
    boot_destructs = []
    matched_any_boot = False

    while pos < len(js_text):
        m = re.match(r'\s*import\s*(?:(\{[^}]*\})\s*from\s*)?"(\./[^"]+\.js)"\s*;?', js_text[pos:])
        if not m:
            break
        spec_braces = m.group(1)
        target_rel = m.group(2)
        target_bn = os.path.basename(target_rel)
        if target_bn in boot_index_map:
            matched_any_boot = True
            if spec_braces:
                destruct = _import_spec_to_destruct(spec_braces[1:-1])
                if destruct:
                    boot_destructs.append(f"const{{{destruct}}}=__nb.m{boot_index_map[target_bn]};")
        else:
            kept_imports.append(m.group(0).strip().rstrip(";") + ";")
        pos += m.end()

    if not matched_any_boot:
        return js_text, False

    body = js_text[pos:].lstrip("\r\n")
    parts = [f'import*as __nb from"{bundle_href}";']
    parts.extend(kept_imports)
    if prefix:
        parts.append(prefix.rstrip())
    parts.extend(boot_destructs)
    parts.append(body)
    return "\n".join(parts), True


def _restore_orig_js_if_present():
    """Keep a pristine backup of original Vite .js chunks so re-running is deterministic and idempotent."""
    assets_dir = os.path.join(CLIENT_DIR, "assets")
    backup_dir = "/opt/nalar/client-orig-assets"
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir, exist_ok=True)
        for p in glob.glob(os.path.join(assets_dir, "*.js")):
            shutil.copy2(p, os.path.join(backup_dir, os.path.basename(p)))
    else:
        for old_bundle in glob.glob(os.path.join(assets_dir, "nalar-boot-core-*.js")):
            os.remove(old_bundle)
        for p in glob.glob(os.path.join(backup_dir, "*.js")):
            shutil.copy2(p, os.path.join(assets_dir, os.path.basename(p)))


def pack_boot_bundle():
    """Bundle all ~195 boot JS chunks into 1 immutable file with zero data: URLs or importmaps."""
    assets_dir = os.path.join(CLIENT_DIR, "assets")
    index_html_path = os.path.join(CLIENT_DIR, "index.html")
    with open(index_html_path, "r", encoding="utf-8") as f:
        html = f.read()

    m_entry = re.search(r'<script\s+type="module"\s+crossorigin\s+src="/assets/(index-[^"]+\.js)"></script>', html)
    if not m_entry:
        print("[brand] Skip boot pack: index-*.js script tag not found")
        return

    entry_name = m_entry.group(1)
    entry_path = os.path.join(assets_dir, entry_name)
    with open(entry_path, "r", encoding="utf-8") as f:
        entry_src = f.read()

    raw_deps = re.findall(r'"(assets/[^"]+\.js)"', entry_src)
    boot_list = list(dict.fromkeys(os.path.basename(d) for d in raw_deps if os.path.basename(d) != entry_name))
    if len(boot_list) < 10:
        print(f"[brand] Skip boot pack: only {len(boot_list)} boot deps found")
        return

    esbuild_pkg = find_esbuild_package()
    if not esbuild_pkg:
        print("[brand] Skip boot pack: esbuild not found (using batched preload fallback)")
        return

    parsed_exports = {}
    hasher = hashlib.sha256()
    hasher.update(entry_name.encode())
    for fn in boot_list:
        p = os.path.join(assets_dir, fn)
        if not os.path.exists(p):
            print(f"[brand] Skip boot pack: missing {fn}")
            return
        with open(p, "r", encoding="utf-8") as f:
            txt = f.read()
        parsed = _parse_trailing_exports(txt)
        if not parsed:
            print(f"[brand] Skip boot pack: non-standard export in {fn}")
            return
        parsed_exports[fn] = parsed
        hasher.update(fn.encode())
        hasher.update(txt.encode("utf-8"))

    bundle_hash = hasher.hexdigest()[:10]
    bundle_filename = f"nalar-boot-core-{bundle_hash}.js"
    bundle_path = os.path.join(assets_dir, bundle_filename)
    bundle_href = f"/assets/{bundle_filename}"
    bundle_rel = f"./{bundle_filename}"

    for old_bundle in glob.glob(os.path.join(assets_dir, "nalar-boot-core-*.js")):
        if os.path.basename(old_bundle) != bundle_filename:
            os.remove(old_bundle)

    entry_code = "\n".join(f'export * as m{i} from "./{fn}";' for i, fn in enumerate(boot_list))
    build_js = f"""
const path = require("path");
const esbuild = require({json.dumps(esbuild_pkg)});
const assetsDir = {json.dumps(assets_dir)};
const bootSet = new Set({json.dumps(boot_list)});
esbuild.build({{
  stdin: {{ contents: {json.dumps(entry_code)}, resolveDir: assetsDir, sourcefile: "nalar-boot-entry.js", loader: "js" }},
  bundle: true,
  format: "esm",
  minify: true,
  target: "esnext",
  outfile: {json.dumps(bundle_path)},
  plugins: [{{
    name: "external-non-boot",
    setup(build) {{
      build.onResolve({{ filter: /^\\.\\// }}, args => {{
        const resolved = path.basename(path.resolve(args.resolveDir, args.path));
        if (bootSet.has(resolved)) return {{ path: path.join(assetsDir, resolved) }};
        return {{ path: "/assets/" + resolved, external: true }};
      }});
    }}
  }}]
}}).catch(e => {{ console.error(e); process.exit(1); }});
"""
    with tempfile.NamedTemporaryFile("w", suffix=".cjs", delete=False) as tf:
        tf.write(build_js)
        tf_path = tf.name
    try:
        subprocess.check_call(["node", tf_path])
    finally:
        if os.path.exists(tf_path):
            os.remove(tf_path)

    # Point main entry directly at the packed core bundle (zero importmap, zero data: URLs)
    updated_entry = re.sub(
        r'P\(async\(\)=>\{let\{startup:e\}=await import\(["`]\./main-[^"`]+["`]\);return\{startup:e\}\},__vite__mapDeps\(\[[^\]]+\]\)\)',
        f'P(async()=>{{let{{m0:{{startup:e}}}}=await import(`{bundle_rel}`);return{{startup:e}}}},[])',
        entry_src,
    )
    if updated_entry != entry_src:
        with open(entry_path, "w", encoding="utf-8") as f:
            f.write(updated_entry)

    # Rewrite static boot imports in lazy chunks to read from the already-cached core bundle
    boot_index_map = {fn: i for i, fn in enumerate(boot_list)}
    rewritten_lazy = 0
    for path in sorted(glob.glob(os.path.join(assets_dir, "*.js"))):
        bn = os.path.basename(path)
        if bn in boot_index_map or bn == entry_name or bn == bundle_filename:
            continue
        with open(path, "r", encoding="utf-8") as f:
            lazy_src = f.read()
        new_lazy, changed = _rewrite_lazy_chunk_header(lazy_src, boot_index_map, bundle_rel)
        if changed:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_lazy)
            rewritten_lazy += 1

    # Replace original boot chunks on disk with tiny standard-ESM shims for any dynamic import() fallback
    bundled_paths = []
    for i, fn in enumerate(boot_list):
        destruct, reexports = parsed_exports[fn]
        shim_js = f'import{{m{i} as m}}from"{bundle_rel}";const{{{",".join(destruct)}}}=m;export{{{",".join(reexports)}}};\n'
        with open(os.path.join(assets_dir, fn), "w", encoding="utf-8") as f:
            f.write(shim_js)
        bundled_paths.append(f"/assets/{fn}")

    bundled_set_json = json.dumps(bundled_paths, separators=(",", ":"))
    pack_block = (
        "<!-- nalar-boot-pack -->\n"
        f"    <script>window.__NALAR_BUNDLED__=new Set({bundled_set_json});</script>\n"
        f'    <link rel="modulepreload" crossorigin href="{bundle_href}" />\n'
        "    <!-- /nalar-boot-pack -->"
    )

    html = re.sub(r"\s*<!-- nalar-boot-pack -->.*?<!-- /nalar-boot-pack -->", "", html, flags=re.DOTALL)
    css_match = re.search(r'<link\s+rel="stylesheet"\s+crossorigin\s+href="/assets/main-[^"]+\.css"\s*/?>', html)
    anchor = css_match.group(0) if css_match else m_entry.group(0)
    html = html.replace(anchor, f"{pack_block}\n    {anchor}", 1)

    with open(index_html_path, "w", encoding="utf-8") as f:
        f.write(html)
    sz_mb = os.path.getsize(bundle_path) / (1024 * 1024)
    print(f"[brand] Packed {len(boot_list)} boot JS modules into {bundle_filename} ({sz_mb:.2f} MB); rewrote {rewritten_lazy} lazy chunks")


if __name__ == "__main__":
    _restore_orig_js_if_present()
    install_logo_assets()
    patch_js_assets()
    patch_index_html()
    patch_manifest()
    pack_boot_bundle()
    print("[brand] Official NALAR rebranding complete.")
