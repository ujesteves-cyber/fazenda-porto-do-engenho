/* ── Estação de Monta e TE – utilitários das telas ──────────── */

const EST = {
    base: '/estacao/api',

    async pedir(metodo, caminho, corpo) {
        const opcoes = { method: metodo };
        if (corpo instanceof FormData) {
            opcoes.body = corpo;
        } else if (corpo !== undefined) {
            opcoes.headers = { 'Content-Type': 'application/json' };
            opcoes.body = JSON.stringify(corpo);
        }
        const res = await fetch(EST.base + caminho, opcoes);
        if (res.status === 401) { window.location.href = '/login'; throw new Error('Sessão expirada.'); }
        let dados = null;
        try { dados = await res.json(); } catch (e) { /* resposta sem JSON */ }
        if (!res.ok) throw new Error((dados && dados.erro) || `Erro ${res.status} ao falar com o servidor.`);
        return dados;
    },
    get(caminho) { return EST.pedir('GET', caminho); },
    post(caminho, corpo) { return EST.pedir('POST', caminho, corpo); },
    put(caminho, corpo) { return EST.pedir('PUT', caminho, corpo); },
    del(caminho) { return EST.pedir('DELETE', caminho); },

    /* Executa uma gravação mostrando o erro do servidor, se houver. */
    async tentar(fn, sucesso) {
        if (EST.gravando) return null;      // duplo clique: a primeira gravação ainda está indo
        EST.gravando = true;
        document.body.classList.add('est-gravando');
        try {
            const r = await fn();
            if (sucesso) EST.aviso(sucesso);
            return r === undefined ? true : r;
        } catch (e) {
            EST.aviso(e.message, true);
            return null;
        } finally {
            EST.gravando = false;
            document.body.classList.remove('est-gravando');
        }
    },

    aviso(msg, erro) {
        let el = document.getElementById('estToast');
        if (!el) {
            el = document.createElement('div');
            el.id = 'estToast';
            el.className = 'est-toast';
            el.setAttribute('role', 'status');
            document.body.appendChild(el);
        }
        el.textContent = msg;
        el.classList.toggle('erro', !!erro);
        el.classList.add('visivel');
        clearTimeout(EST._t);
        EST._t = setTimeout(() => el.classList.remove('visivel'), erro ? 6000 : 2600);
    },

    abrir(id) { document.getElementById(id).classList.add('aberto'); },
    fechar(id) { document.getElementById(id).classList.remove('aberto'); },

    esc(v) {
        return String(v === null || v === undefined ? '' : v)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    },

    /* Formatação */
    data(iso, curto) {
        if (!iso) return '–';
        const [a, m, d] = String(iso).slice(0, 10).split('-');
        return curto ? `${d}/${m}` : `${d}/${m}/${a}`;
    },
    mes(anoMes) {
        const nomes = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
        const [a, m] = anoMes.split('-');
        return `${nomes[Number(m) - 1]}/${a.slice(2)}`;
    },
    pct(v, casas = 1) {
        if (v === null || v === undefined) return '–';
        return (v * 100).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas }) + '%';
    },
    num(v, casas = 0) {
        if (v === null || v === undefined || v === '') return '–';
        return Number(v).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
    },
    brl(v, casas = 2) {
        if (v === null || v === undefined) return '–';
        return 'R$ ' + Number(v).toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
    },
    /* Número digitado à brasileira ("1.234,56") → "1234.56"; e o caminho de volta para o campo */
    dec(v) {
        v = String(v === null || v === undefined ? '' : v).replace(/\s/g, '');
        if (v.includes(',')) return v.replace(/\./g, '').replace(',', '.');
        // "1.500" sem vírgula é milhar (mil e quinhentos), não um e meio
        if (/^[1-9]\d{0,2}(\.\d{3})+$/.test(v)) return v.replace(/\./g, '');
        return v;
    },
    campo(n) {
        return (n === null || n === undefined || n === '') ? '' : String(n).replace('.', ',');
    },
    hoje() {
        const d = new Date();
        return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    },

    /* Etiqueta colorida do resultado/status (sempre com o texto) */
    classeResultado(r) {
        if (!r) return '';
        if (r.startsWith('Prenhe')) return 'prenhe';
        if (r.startsWith('Vazia')) return 'vazia';
        if (r.startsWith('Aguardando') || r === 'Em protocolo') return 'aguardando';
        if (r.startsWith('Perda')) return 'perda';
        if (r === 'DG atrasado') return 'alerta';
        return '';
    },
    tag(r) {
        if (!r) return '';
        return `<span class="est-tag ${EST.classeResultado(r)}">${EST.esc(r)}</span>`;
    },

    opcoes(lista, atual, vazio) {
        const itens = (lista || []).map(v =>
            `<option value="${EST.esc(v)}"${v === atual ? ' selected' : ''}>${EST.esc(v)}</option>`);
        if (vazio !== undefined) itens.unshift(`<option value="">${EST.esc(vazio)}</option>`);
        if (atual && !(lista || []).includes(atual)) {
            itens.push(`<option value="${EST.esc(atual)}" selected>${EST.esc(atual)}</option>`);
        }
        return itens.join('');
    },
    datalist(id, lista) {
        let el = document.getElementById(id);
        if (!el) { el = document.createElement('datalist'); el.id = id; document.body.appendChild(el); }
        el.innerHTML = (lista || []).map(v => `<option value="${EST.esc(v)}">`).join('');
    },

    /* Lê/preenche formulários pelos atributos name */
    ler(form) {
        const d = {};
        form.querySelectorAll('[name]').forEach(el => {
            if (el.type === 'checkbox') d[el.name] = el.checked ? 1 : 0;
            else if (el.type === 'radio') { if (el.checked) d[el.name] = el.value; }
            else d[el.name] = el.value.trim();
        });
        return d;
    },
    preencher(form, d) {
        form.querySelectorAll('[name]').forEach(el => {
            const v = d ? d[el.name] : null;
            if (el.type === 'checkbox') el.checked = !!v;
            else if (el.type === 'radio') el.checked = (String(v) === el.value);
            else el.value = (v === null || v === undefined) ? '' : v;
        });
    },

    /* Padrões dos gráficos (Chart.js) */
    cores: { s1: '#1757AC', s2: '#D01B20', s3: '#F2A600', tinta: '#1A1A1A', grade: '#E7E7E7', eixo: '#666666' },
    eixos(extraY = {}, extraX = {}) {
        return {
            x: { grid: { display: false }, border: { color: '#C2C2C2' }, ticks: { color: EST.cores.eixo }, ...extraX },
            y: { beginAtZero: true, grid: { color: EST.cores.grade }, border: { display: false },
                 ticks: { color: EST.cores.eixo }, ...extraY },
        };
    },
};

document.addEventListener('keydown', e => {
    if (e.key === 'Escape') document.querySelectorAll('.est-modal.aberto').forEach(m => m.classList.remove('aberto'));
});
