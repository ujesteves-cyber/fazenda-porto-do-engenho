/* ── Estação de Monta – ordenar e filtrar pelas colunas ──────────
   Vale para toda tabela .est-tabela da página (fora dos formulários).
   Clique no título ordena (menor→maior, maior→menor, volta ao normal);
   o funil ao lado abre o filtro da coluna.

   A célula pode dizer o que vale para ordenar e para filtrar:
     data-ord="2026-10-30"   valor usado na ordenação
     data-filtro="Prenhe"    valor que aparece na lista do filtro
   Sem isso, vale o texto da célula. Linhas .total ficam sempre no fim. */

const ESTTAB = (() => {
    const estados = new Map();          // tabela -> estado
    const MIN_LINHAS_FILTRO = 8;        // tabela pequena não precisa de funil
    const MAX_VALORES = 80;
    const VAZIO = '(vazio)';
    let painel = null, aberto = null;   // filtro aberto: { tabela, col, th }

    const plano = s => String(s).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
    const esc = s => EST.esc(s);

    function texto(td) {
        if (!td) return '';
        return [...td.childNodes].map(n => n.textContent.trim()).filter(Boolean).join(' ')
            .replace(/\s+/g, ' ').trim();
    }
    function valorFiltro(td) {
        if (!td) return VAZIO;
        const v = td.dataset.filtro !== undefined ? td.dataset.filtro : texto(td);
        return (v === '' || v === '–') ? VAZIO : v;
    }
    function valorOrdem(td) {
        if (!td) return '';
        const v = td.dataset.ord !== undefined ? td.dataset.ord : texto(td);
        return v === '–' ? '' : v;
    }
    /* "1.234,56", "R$ 12,00", "57,9%" → número; senão null */
    function numero(v) {
        const s = v.replace(/R\$|%|\s/g, '');
        if (!/^-?[\d.]*,?\d+$/.test(s) || !/\d/.test(s)) return null;
        const n = s.includes(',') ? s.replace(/\./g, '').replace(',', '.')
            : (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(s) ? s.replace(/\./g, '') : s);
        return Number.isFinite(Number(n)) ? Number(n) : null;
    }
    /* "30/10/2026" → "2026-10-30"; ISO fica como está; senão null */
    function dataIso(v) {
        let m = v.match(/^(\d{2})\/(\d{2})\/(\d{4})$/);
        if (m) return `${m[3]}-${m[2]}-${m[1]}`;
        m = v.match(/^\d{4}-\d{2}-\d{2}$/);
        return m ? v : null;
    }

    function linhas(tabela) {
        const corpo = tabela.tBodies[0];
        const todas = corpo ? [...corpo.rows] : [];
        const dados = todas.filter(tr => !tr.classList.contains('total')
            && !(tr.cells.length === 1 && tr.cells[0].colSpan > 1));
        return { corpo, todas, dados, fixas: todas.filter(tr => !dados.includes(tr)) };
    }

    function comparador(dados, col, dir) {
        const valores = dados.map(tr => valorOrdem(tr.cells[col]));
        const cheios = valores.filter(v => v !== '');
        let chave;
        if (cheios.length && cheios.every(v => numero(v) !== null)) chave = v => numero(v);
        else if (cheios.length && cheios.every(v => dataIso(v) !== null)) chave = v => dataIso(v);
        else chave = null;
        const cmp = new Intl.Collator('pt-BR', { numeric: true, sensitivity: 'base' });
        return (a, b) => {
            const va = valorOrdem(a.cells[col]), vb = valorOrdem(b.cells[col]);
            if (va === '' || vb === '') return (va === '') - (vb === '');     // vazios por último
            if (!chave) return dir * cmp.compare(va, vb);
            const ka = chave(va), kb = chave(vb);
            return dir * (ka < kb ? -1 : ka > kb ? 1 : 0);
        };
    }

    function passa(tr, filtros) {
        for (const [col, f] of Object.entries(filtros)) {
            const td = tr.cells[col];
            if (f.fora.size && f.fora.has(valorFiltro(td))) return false;
            if (f.texto && !plano(`${texto(td)} ${td ? td.dataset.filtro || '' : ''}`).includes(plano(f.texto))) return false;
        }
        return true;
    }
    const ativo = f => f && (f.texto || f.fora.size);

    function aplicar(tabela) {
        const est = estados.get(tabela);
        if (!est) return;
        const { corpo, dados, fixas } = linhas(tabela);
        if (!corpo) return;
        dados.forEach(tr => { if (tr._ordem === undefined) tr._ordem = est.seq++; });
        fixas.forEach(tr => { if (tr._ordem === undefined) tr._ordem = est.seq++; });

        const filtros = Object.fromEntries(Object.entries(est.filtros).filter(([, f]) => ativo(f)));
        let visiveis = 0;
        dados.forEach(tr => { tr.hidden = !passa(tr, filtros); visiveis += !tr.hidden; });

        const ordenadas = est.ordem
            ? dados.slice().sort(comparador(dados, est.ordem.col, est.ordem.dir)).concat(fixas)
            : dados.concat(fixas).sort((a, b) => a._ordem - b._ordem);
        if (ordenadas.some((tr, i) => corpo.rows[i] !== tr)) ordenadas.forEach(tr => corpo.appendChild(tr));
        est.observador.takeRecords();       // estas mudanças são nossas, não um novo desenho

        // títulos
        est.ths.forEach(({ th, col }) => {
            const o = est.ordem && est.ordem.col === col ? est.ordem.dir : 0;
            th.setAttribute('aria-sort', o === 1 ? 'ascending' : o === -1 ? 'descending' : 'none');
            th.querySelector('.seta').textContent = o === 1 ? '▲' : o === -1 ? '▼' : '';
            th.querySelector('.est-th-filtro').classList.toggle('ativo', !!ativo(est.filtros[col]));
        });
        tabela.classList.toggle('est-com-funil', dados.length >= MIN_LINHAS_FILTRO || Object.keys(filtros).length > 0);

        const n = Object.keys(filtros).length;
        est.info.hidden = !n;
        if (n) {
            est.info.querySelector('span').textContent =
                `Filtro nas colunas: mostrando ${visiveis} de ${dados.length} linhas.`
                + (fixas.some(tr => tr.classList.contains('total')) ? ' O total continua sendo o de todas as linhas.' : '');
        }
        tabela.dispatchEvent(new CustomEvent('est:tabela', { detail: { visiveis, total: dados.length } }));
    }

    function ordenar(tabela, col, dir) {
        const est = estados.get(tabela);
        if (dir === undefined) {
            const atual = est.ordem && est.ordem.col === col ? est.ordem.dir : 0;
            dir = atual === 0 ? 1 : atual === 1 ? -1 : 0;
        }
        est.ordem = dir ? { col, dir } : null;
        aplicar(tabela);
    }

    /* ── painel do filtro ── */
    function fechar() {
        if (painel) painel.hidden = true;
        if (aberto) aberto.th.querySelector('.est-th-filtro').setAttribute('aria-expanded', 'false');
        aberto = null;
    }
    function desenharValores() {
        const { tabela, col } = aberto;
        const est = estados.get(tabela);
        const f = est.filtros[col];
        const contagem = new Map();
        linhas(tabela).dados.forEach(tr => {
            const v = valorFiltro(tr.cells[col]);
            contagem.set(v, (contagem.get(v) || 0) + 1);
        });
        const cmp = new Intl.Collator('pt-BR', { numeric: true, sensitivity: 'base' });
        const valores = [...contagem.keys()].sort((a, b) => (a === VAZIO) - (b === VAZIO) || cmp.compare(a, b));
        const lista = painel.querySelector('.valores');
        if (valores.length > MAX_VALORES) {
            lista.innerHTML = `<p class="muitos">${valores.length} valores diferentes: use o campo acima para procurar.</p>`;
            return;
        }
        lista.innerHTML = `<label class="tudo"><input type="checkbox" data-tudo ${f.fora.size ? '' : 'checked'}> (Selecionar tudo)</label>`
            + valores.map(v => `<label><input type="checkbox" value="${esc(v)}" ${f.fora.has(v) ? '' : 'checked'}>
                <span>${esc(v)}</span><b>${contagem.get(v)}</b></label>`).join('');
    }
    function abrir(tabela, col, th) {
        if (aberto && aberto.tabela === tabela && aberto.col === col) return fechar();
        fechar();
        const est = estados.get(tabela);
        est.filtros[col] = est.filtros[col] || { texto: '', fora: new Set() };
        if (!painel) {
            painel = document.createElement('div');
            painel.className = 'est-filtro-painel';
            painel.setAttribute('role', 'dialog');
            painel.innerHTML = `
                <div class="ordem">
                    <button type="button" data-dir="1">▲ Menor → maior</button>
                    <button type="button" data-dir="-1">▼ Maior → menor</button>
                </div>
                <input type="search" placeholder="Contém…" aria-label="Filtrar por texto" autocomplete="off">
                <div class="valores"></div>
                <div class="rodape">
                    <button type="button" class="est-link" data-limpar>Limpar filtro</button>
                    <button type="button" class="btn btn-black btn-sm" data-fechar>OK</button>
                </div>`;
            document.body.appendChild(painel);
            painel.addEventListener('input', e => {
                if (!aberto || e.target.type !== 'search') return;
                estados.get(aberto.tabela).filtros[aberto.col].texto = e.target.value.trim();
                aplicar(aberto.tabela);
            });
            painel.addEventListener('change', e => {
                if (!aberto || e.target.type !== 'checkbox') return;
                const f = estados.get(aberto.tabela).filtros[aberto.col];
                if (e.target.dataset.tudo !== undefined) {
                    f.fora.clear();
                    if (!e.target.checked) painel.querySelectorAll('.valores input[value]').forEach(i => f.fora.add(i.value));
                    desenharValores();
                } else {
                    e.target.checked ? f.fora.delete(e.target.value) : f.fora.add(e.target.value);
                    painel.querySelector('[data-tudo]').checked = f.fora.size === 0;
                }
                aplicar(aberto.tabela);
            });
            painel.addEventListener('click', e => {
                if (!aberto) return;
                const b = e.target.closest('button');
                if (!b) return;
                if (b.dataset.dir) { ordenar(aberto.tabela, aberto.col, Number(b.dataset.dir)); fechar(); }
                else if (b.dataset.limpar !== undefined) {
                    estados.get(aberto.tabela).filtros[aberto.col] = { texto: '', fora: new Set() };
                    painel.querySelector('input[type=search]').value = '';
                    desenharValores();
                    aplicar(aberto.tabela);
                } else if (b.dataset.fechar !== undefined) fechar();
            });
        }
        aberto = { tabela, col, th };
        painel.querySelector('input[type=search]').value = est.filtros[col].texto;
        painel.setAttribute('aria-label', `Filtro da coluna ${texto(th)}`);
        desenharValores();
        painel.hidden = false;
        th.querySelector('.est-th-filtro').setAttribute('aria-expanded', 'true');
        const r = th.getBoundingClientRect();
        const largura = Math.min(280, window.innerWidth - 16);
        painel.style.width = largura + 'px';
        painel.style.left = Math.max(8, Math.min(r.left, window.innerWidth - largura - 8)) + window.scrollX + 'px';
        painel.style.top = r.bottom + window.scrollY + 4 + 'px';
        painel.querySelector('input[type=search]').focus({ preventScroll: true });
    }

    function preparar(tabela) {
        if (estados.has(tabela) || !tabela.tHead || !tabela.tBodies[0]) return;
        const ths = [];
        [...tabela.tHead.rows[0].cells].forEach((th, col) => {
            const rotulo = th.textContent.trim();
            if (!rotulo || th.dataset.fixa !== undefined) return;
            th.innerHTML = `<span class="est-th"><button type="button" class="est-th-ord" title="Ordenar por ${esc(rotulo)}">${th.innerHTML}<span class="seta" aria-hidden="true"></span></button>`
                + `<button type="button" class="est-th-filtro" aria-label="Filtrar ${esc(rotulo)}" aria-expanded="false" title="Filtrar ${esc(rotulo)}">`
                + '<svg viewBox="0 0 16 16" width="11" height="11" aria-hidden="true"><path d="M1.5 2h13l-5 6.2V14l-3-1.6V8.2z" fill="currentColor"/></svg></button></span>';
            th.setAttribute('aria-sort', 'none');
            th.querySelector('.est-th-ord').addEventListener('click', () => ordenar(tabela, col));
            th.querySelector('.est-th-filtro').addEventListener('click', e => { e.stopPropagation(); abrir(tabela, col, th); });
            ths.push({ th, col });
        });
        if (!ths.length) return;
        const info = document.createElement('p');
        info.className = 'est-nota est-filtro-info';
        info.hidden = true;
        info.innerHTML = '<span></span> <button type="button" class="est-link">Limpar filtros</button>';
        (tabela.closest('.est-rolagem') || tabela).after(info);
        info.querySelector('button').addEventListener('click', () => {
            estados.get(tabela).filtros = {};
            fechar();
            aplicar(tabela);
        });
        const observador = new MutationObserver(() => {
            if (aberto && aberto.tabela === tabela) desenharValores();
            aplicar(tabela);
        });
        estados.set(tabela, { ordem: null, filtros: {}, ths, info, observador, seq: 0 });
        observador.observe(tabela.tBodies[0], { childList: true });
        aplicar(tabela);
    }

    function iniciar() {
        document.querySelectorAll('table.est-tabela').forEach(t => {
            if (!t.closest('.est-modal') && t.dataset.fixa === undefined) preparar(t);
        });
    }
    document.addEventListener('DOMContentLoaded', iniciar);
    document.addEventListener('click', e => {
        if (aberto && !painel.contains(e.target) && !e.target.closest('.est-th-filtro')) fechar();
    });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') fechar(); });
    window.addEventListener('resize', fechar);

    return { iniciar, aplicar, ordenar };
})();
