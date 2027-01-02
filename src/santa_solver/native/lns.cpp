// lns.cpp: value-DAG large-neighbourhood search for Elf Calculator programs (our own code).
// Build: clang++ -std=c++17 -O3 -march=native -o lns lns.cpp   (g++ works too)
// Input (stdin), one block per puzzle:
//   P <id> <k> s1..sk <m> t1..tm <limit> <regs> <n>
//   then n lines: <op> <i> <j> <d>      (op is one of + - * /)
// Output (stdout), one block per improved puzzle:
//   R <id> <n_old> <n_new>
//   then n_new lines: <op> <i> <j> <d>
// Options: --time T (seconds per puzzle), --seed S, --deep D (0: depth<=3, 1: + streamed depth 4),
//          --eq P (probability of accepting equal-cost moves), --K k (pool size for the depth-4 stream)
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <map>
#include <queue>
#include <random>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
typedef unsigned long long u64;
typedef __int128 i128;

static double now() { return chrono::duration<double>(chrono::steady_clock::now().time_since_epoch()).count(); }
static mt19937_64 rng(12345);

// ---------------- hash table: u64 key (>0) -> int ----------------
struct HT {
    vector<u64> k; vector<int> v; u64 mask = 0; size_t cnt = 0;
    void init(size_t n) {
        size_t cap = 16; while (cap < n * 2 + 16) cap <<= 1;
        if (k.size() != cap) { k.assign(cap, 0); v.assign(cap, -1); } else { fill(k.begin(), k.end(), 0); }
        mask = cap - 1; cnt = 0;
    }
    static inline u64 h(u64 x) { x ^= x >> 31; x *= 0x9e3779b97f4a7c15ULL; x ^= x >> 29; return x; }
    inline int get(u64 key) const {
        u64 i = h(key) & mask;
        while (true) { u64 kk = k[i]; if (kk == key) return v[i]; if (kk == 0) return -1; i = (i + 1) & mask; }
    }
    inline bool put(u64 key, int val) {  // insert if absent
        u64 i = h(key) & mask;
        while (true) {
            u64 kk = k[i];
            if (kk == key) return false;
            if (kk == 0) { k[i] = key; v[i] = val; cnt++; return true; }
            i = (i + 1) & mask;
        }
    }
};

// ops: 1 '+', 2 '-', 3 '*', 4 '/'
static const char OPC[5] = {'?', '+', '-', '*', '/'};
static inline bool apply_op(int op, u64 a, u64 b, u64 L, u64& r) {
    switch (op) {
        case 1: r = a + b; return r <= L;
        case 2: if (a <= b) return false; r = a - b; return true;
        case 3: { i128 p = (i128)a * b; if (p > (i128)L) return false; r = (u64)p; return true; }
        case 4: if (b == 0 || a % b) return false; r = a / b; return r >= 1;
    }
    return false;
}

struct Step { int op; u64 a, b, r; };  // r = a op b (values)

// inverse candidates: T = w op x (side 0) or T = x op w (side 1)
struct Inv { u64 w; int op; int side; };
static inline int inverses(u64 T, u64 x, u64 L, Inv* out) {
    int n = 0;
    if (T > x) out[n++] = {T - x, 1, 0};
    if (x <= L - T) out[n++] = {T + x, 2, 0};
    if (x > T) out[n++] = {x - T, 2, 1};
    if (x > 1 && T % x == 0) out[n++] = {T / x, 3, 0};
    if (x > 1) { i128 p = (i128)T * x; if (p <= (i128)L) out[n++] = {(u64)p, 4, 0}; }
    if (x > T && x % T == 0) out[n++] = {x / T, 4, 1};
    return n;
}
static inline Step mk(const Inv& iv, u64 x, u64 T) {
    if (iv.side == 0) return {iv.op, iv.w, x, T};
    return {iv.op, x, iv.w, T};
}

// ---------------- searcher over a value pool ----------------
struct Searcher {
    u64 L = 0;
    vector<u64> pool; HT poolH;
    vector<u64> f1v; vector<int> f1op, f1a, f1b; HT f1H;
    HT needH; vector<u64> needT; vector<Step> needS1, needS2; vector<int> needKind;  // for depth-4
    int K4 = 40; bool deep = false;

    void setPool(const vector<u64>& p, u64 lim) {
        L = lim; pool = p;
        poolH.init(pool.size());
        for (size_t i = 0; i < pool.size(); i++) poolH.put(pool[i], (int)i);
        buildF1();
    }
    void addF1(u64 r, int op, int a, int b) {
        if (poolH.get(r) >= 0) return;
        if (f1H.put(r, (int)f1v.size())) { f1v.push_back(r); f1op.push_back(op); f1a.push_back(a); f1b.push_back(b); }
    }
    void buildF1() {
        size_t n = pool.size();
        f1v.clear(); f1op.clear(); f1a.clear(); f1b.clear();
        f1H.init(n * n * 2 + 64);
        for (size_t i = 0; i < n; i++) for (size_t j = i; j < n; j++) {
            u64 a = pool[i], b = pool[j]; int ia = i, ib = j;
            if (a > b) { swap(a, b); swap(ia, ib); }
            u64 r;
            if (apply_op(1, a, b, L, r)) addF1(r, 1, ia, ib);
            if (apply_op(3, a, b, L, r)) addF1(r, 3, ia, ib);
            if (b > a) addF1(b - a, 2, ib, ia);
            if (b % a == 0) addF1(b / a, 4, ib, ia);
        }
    }
    // append a new value v (built earlier in this move) to the pool
    void extendPool(u64 v) {
        if (poolH.get(v) >= 0) return;
        int iv = pool.size(); pool.push_back(v); poolH.put(v, iv);
        // rehash if needed
        if (poolH.cnt * 2 + 16 > poolH.k.size()) { poolH.init(pool.size()); for (size_t i = 0; i < pool.size(); i++) poolH.put(pool[i], i); }
        // a value that was in F1 is now in the pool; leave its F1 entry (harmless: cost 1 > 0, we check pool first)
        size_t need = f1v.size() + pool.size() * 4 + 16;
        if (need * 2 > f1H.k.size()) { f1H.init(need * 2); for (size_t i = 0; i < f1v.size(); i++) f1H.put(f1v[i], i); }
        for (int j = 0; j <= iv; j++) {
            u64 a = pool[j], b = v; int ia = j, ib = iv;
            if (a > b) { swap(a, b); swap(ia, ib); }
            u64 r;
            if (apply_op(1, a, b, L, r)) addF1(r, 1, ia, ib);
            if (apply_op(3, a, b, L, r)) addF1(r, 3, ia, ib);
            if (b > a) addF1(b - a, 2, ib, ia);
            if (b % a == 0) addF1(b / a, 4, ib, ia);
        }
    }
    Step f1step(int idx) const { return {f1op[idx], pool[f1a[idx]], pool[f1b[idx]], f1v[idx]}; }
    inline bool inPool(u64 x) const { return poolH.get(x) >= 0; }
    inline int inF1(u64 x) const { return f1H.get(x); }

    // cheapest derivation of T with cost <= maxc (cost = number of new instructions). returns cost or -1.
    int find(u64 T, int maxc, vector<Step>& out) {
        out.clear();
        if (inPool(T)) return 0;
        if (maxc < 1) return -1;
        int id = inF1(T);
        if (id >= 0) { out.push_back(f1step(id)); return 1; }
        if (maxc < 2) return -1;
        Inv iv[6], iv2[6];
        size_t n = pool.size();
        // cost 2: T = u op x, u in F1
        for (size_t i = 0; i < n; i++) {
            u64 x = pool[i]; int c = inverses(T, x, L, iv);
            for (int q = 0; q < c; q++) {
                int u = inF1(iv[q].w);
                if (u >= 0) { out.push_back(f1step(u)); out.push_back(mk(iv[q], x, T)); return 2; }
            }
        }
        if (T % 2 == 0) { int u = inF1(T / 2); if (u >= 0) { out.push_back(f1step(u)); out.push_back({1, T / 2, T / 2, T}); return 2; } }
        { u64 s = (u64)sqrtl((long double)T); while (s * s > T) s--; while ((s + 1) * (s + 1) <= T) s++;
          if (s * s == T) { int u = inF1(s); if (u >= 0) { out.push_back(f1step(u)); out.push_back({3, s, s, T}); return 2; } } }
        if (maxc < 3) return -1;
        // cost 3a: tree T = u1 op u2 (both in F1)
        for (size_t a = 0; a < f1v.size(); a++) {
            u64 x = f1v[a]; if (inPool(x)) continue;
            int c = inverses(T, x, L, iv);
            for (int q = 0; q < c; q++) {
                if (iv[q].w == x) continue;
                int u = inF1(iv[q].w);
                if (u >= 0 && !inPool(iv[q].w)) { out.push_back(f1step(a)); out.push_back(f1step(u)); out.push_back(mk(iv[q], x, T)); return 3; }
            }
        }
        // cost 3b: chain T = (u op y) op x, u in F1
        for (size_t i = 0; i < n; i++) {
            u64 x = pool[i]; int c = inverses(T, x, L, iv);
            for (int q = 0; q < c; q++) {
                u64 w1 = iv[q].w; if (inPool(w1)) continue;
                for (size_t j = 0; j < n; j++) {
                    u64 y = pool[j]; int c2 = inverses(w1, y, L, iv2);
                    for (int q2 = 0; q2 < c2; q2++) {
                        int u = inF1(iv2[q2].w);
                        if (u >= 0 && !inPool(iv2[q2].w)) {
                            out.push_back(f1step(u)); out.push_back(mk(iv2[q2], y, w1)); out.push_back(mk(iv[q], x, T)); return 3;
                        }
                    }
                }
                // w1 = u + u or u * u
                if (w1 % 2 == 0) { int u = inF1(w1 / 2); if (u >= 0 && !inPool(w1 / 2)) { out.push_back(f1step(u)); out.push_back({1, w1 / 2, w1 / 2, w1}); out.push_back(mk(iv[q], x, T)); return 3; } }
            }
        }
        if (maxc < 4 || !deep) return -1;
        return find4(T, out);
    }

    // depth 4 by streaming F2 = F1 op pool[0..K) against a hash of needed values:
    //   kind 0: need = inv(T, u), u in F1           -> T = w op u      (w in F2, u in F1)
    //   kind 1: need = inv(inv(T, x), y), x,y pool  -> T = ((w op y) op x)
    int find4(u64 T, vector<Step>& out) {
        Inv iv[6], iv2[6];
        size_t n = pool.size();
        needT.clear(); needS1.clear(); needS2.clear(); needKind.clear();
        needH.init(f1v.size() * 3 + n * K4 * 12 + 64);
        for (size_t a = 0; a < f1v.size(); a++) {
            u64 x = f1v[a]; if (inPool(x)) continue;
            int c = inverses(T, x, L, iv);
            for (int q = 0; q < c; q++) {
                u64 w = iv[q].w; if (inPool(w) || inF1(w) >= 0) continue;
                if (needH.put(w, needT.size())) { needT.push_back(w); needS1.push_back(f1step(a)); needS2.push_back(mk(iv[q], x, T)); needKind.push_back(0); }
            }
        }
        for (size_t i = 0; i < n; i++) {
            u64 x = pool[i]; int c = inverses(T, x, L, iv);
            for (int q = 0; q < c; q++) {
                u64 w1 = iv[q].w; if (inPool(w1) || inF1(w1) >= 0) continue;
                for (size_t j = 0; j < min(n, (size_t)K4); j++) {
                    u64 y = pool[j]; int c2 = inverses(w1, y, L, iv2);
                    for (int q2 = 0; q2 < c2; q2++) {
                        u64 w = iv2[q2].w; if (inPool(w) || inF1(w) >= 0) continue;
                        if (needH.put(w, needT.size())) { needT.push_back(w); needS1.push_back(mk(iv2[q2], y, w1)); needS2.push_back(mk(iv[q], x, T)); needKind.push_back(1); }
                    }
                }
            }
        }
        // stream F2 = u op y, u in F1, y in first K pool entries (pool is sorted by usefulness by the caller)
        size_t K = min(n, (size_t)K4);
        for (size_t a = 0; a < f1v.size(); a++) {
            u64 u = f1v[a];
            for (size_t j = 0; j < K; j++) {
                u64 y = pool[j]; u64 r;
                for (int op = 1; op <= 4; op++) {
                    for (int side = 0; side < 2; side++) {
                        if (side == 1 && (op == 1 || op == 3)) continue;
                        bool ok = side == 0 ? apply_op(op, u, y, L, r) : apply_op(op, y, u, L, r);
                        if (!ok) continue;
                        int id = needH.get(r);
                        if (id < 0) continue;
                        // check that the needed partner does not collide with the F1 value itself
                        Step s0 = f1step(a);
                        Step s1 = side == 0 ? Step{op, u, y, r} : Step{op, y, u, r};
                        out.clear(); out.push_back(s0); out.push_back(s1);
                        if (needKind[id] == 0) {
                            // needS1 is the F1 partner step; needS2 makes T from r and partner
                            out.push_back(needS1[id]); out.push_back(needS2[id]);
                        } else {
                            out.push_back(needS1[id]); out.push_back(needS2[id]);
                        }
                        return 4;
                    }
                }
            }
        }
        out.clear();
        return -1;
    }
};

// ---------------- the value DAG ----------------
struct Node { u64 v; int op; int a, b; double pos; };  // op 0 = start value
struct Puzzle { string id; vector<u64> start, targets; u64 L; int regs; vector<array<int, 4>> prog; };

struct Dag {
    const Puzzle* P = nullptr;
    vector<Node> N;     // topological order; starts first
    int ks = 0;
    unordered_map<u64, int> idx;
    void reindex() { idx.clear(); for (int i = 0; i < (int)N.size(); i++) idx[N[i].v] = i; }
    int count() const { return (int)N.size() - ks; }

    bool fromProgram(const Puzzle& p) {
        P = &p; N.clear(); ks = p.start.size();
        vector<int> reg(p.regs, -1);
        unordered_map<u64, int> m;
        for (int k = 0; k < ks; k++) {
            if (m.count(p.start[k])) { reg[k] = m[p.start[k]]; continue; }
            N.push_back({p.start[k], 0, -1, -1, -1.0 + k * 1e-3}); m[p.start[k]] = N.size() - 1; reg[k] = N.size() - 1;
        }
        ks = N.size();
        for (size_t t = 0; t < p.prog.size(); t++) {
            auto& in = p.prog[t]; int op = 0;
            switch (in[0]) { case '+': op = 1; break; case '-': op = 2; break; case '*': op = 3; break; case '/': op = 4; break; }
            int a = reg[in[1]], b = reg[in[2]]; if (a < 0 || b < 0) return false;
            u64 r; if (!apply_op(op, N[a].v, N[b].v, p.L, r)) return false;
            auto it = m.find(r);
            if (it != m.end()) { reg[in[3]] = it->second; continue; }
            N.push_back({r, op, a, b, (double)t}); m[r] = N.size() - 1; reg[in[3]] = N.size() - 1;
        }
        clean();
        return true;
    }
    // keep target nodes + ancestors (starts always kept), keep order
    void clean() {
        int n = N.size(); vector<char> keep(n, 0);
        unordered_map<u64, int> m; for (int i = 0; i < n; i++) m[N[i].v] = i;
        vector<int> st;
        for (u64 t : P->targets) { auto it = m.find(t); if (it != m.end()) st.push_back(it->second); }
        while (!st.empty()) { int x = st.back(); st.pop_back(); if (keep[x]) continue; keep[x] = 1; if (N[x].op) { st.push_back(N[x].a); st.push_back(N[x].b); } }
        for (int i = 0; i < ks; i++) keep[i] = 1;
        vector<int> rem(n, -1); vector<Node> M;
        for (int i = 0; i < n; i++) if (keep[i]) { rem[i] = M.size(); M.push_back(N[i]); }
        for (auto& x : M) if (x.op) { x.a = rem[x.a]; x.b = rem[x.b]; }
        N.swap(M); reindex();
    }
    bool covers() const {
        for (u64 t : P->targets) if (!idx.count(t)) return false;
        return true;
    }
    // max register pressure of the current order (live values at each instruction, +1 for the result)
    int pressure() const {
        int n = N.size(); vector<int> last(n, -1);
        for (int i = 0; i < n; i++) if (N[i].op) { last[N[i].a] = max(last[N[i].a], i); last[N[i].b] = max(last[N[i].b], i); }
        vector<int> lastAt(n, 0);
        for (int i = 0; i < n; i++) if (last[i] > i) lastAt[last[i]]++;
        int cur = 0;
        for (int i = 0; i < n; i++) if (N[i].op == 0 && last[i] > i) cur++;
        int mx = cur;
        for (int i = 0; i < n; i++) {
            if (N[i].op == 0) continue;
            int need = cur - lastAt[i] + 1;
            mx = max(mx, need);
            cur -= lastAt[i];
            if (last[i] > i) cur++;
        }
        return mx;
    }
    // topological re-sort by pos (stable), then greedy list scheduling if pressure too high
    void topo() {
        int n = N.size(); vector<vector<int>> us(n); vector<int> indeg(n, 0);
        for (int i = 0; i < n; i++) if (N[i].op) { us[N[i].a].push_back(i); indeg[i]++; if (N[i].b != N[i].a) { us[N[i].b].push_back(i); indeg[i]++; } }
        priority_queue<pair<double, int>, vector<pair<double, int>>, greater<pair<double, int>>> pq;
        for (int i = 0; i < n; i++) if (!indeg[i]) pq.push({N[i].op ? N[i].pos : -1e9 + i, i});
        vector<int> ord;
        while (!pq.empty()) { int x = pq.top().second; pq.pop(); ord.push_back(x); for (int y : us[x]) if (--indeg[y] == 0) pq.push({N[y].pos, y}); }
        permute(ord);
    }
    void permute(const vector<int>& ord) {
        int n = N.size(); vector<int> rem(n); for (int i = 0; i < n; i++) rem[ord[i]] = i;
        vector<Node> M(n); for (int i = 0; i < n; i++) { M[i] = N[ord[i]]; M[i].pos = i; }
        for (auto& x : M) if (x.op) { x.a = rem[x.a]; x.b = rem[x.b]; }
        // starts must stay first in original order
        N.swap(M); reindex();
    }
    void listSchedule() {
        int n = N.size(); vector<vector<int>> us(n); vector<int> indeg(n, 0), remUses(n, 0);
        for (int i = 0; i < n; i++) if (N[i].op) {
            us[N[i].a].push_back(i); indeg[i]++; remUses[N[i].a]++;
            if (N[i].b != N[i].a) { us[N[i].b].push_back(i); indeg[i]++; remUses[N[i].b]++; }
        }
        vector<int> ord; vector<char> ready(n, 0), done(n, 0);
        for (int i = 0; i < ks; i++) { ord.push_back(i); done[i] = 1; }
        for (int i = 0; i < ks; i++) for (int y : us[i]) if (--indeg[y] == 0) ready[y] = 1;
        for (int step = ks; step < n; step++) {
            int best = -1; double bs = 1e18;
            for (int i = ks; i < n; i++) if (ready[i] && !done[i]) {
                int fr = 0;
                if (remUses[N[i].a] == 1) fr++;
                if (N[i].b != N[i].a && remUses[N[i].b] == 1) fr++;
                double s = (us[i].empty() ? 0 : 1) - fr + 1e-6 * N[i].pos;
                if (s < bs) { bs = s; best = i; }
            }
            if (best < 0) break;
            done[best] = 1; ready[best] = 0; ord.push_back(best);
            remUses[N[best].a]--; if (N[best].b != N[best].a) remUses[N[best].b]--;
            for (int y : us[best]) if (--indeg[y] == 0) ready[y] = 1;
        }
        if ((int)ord.size() == n) permute(ord);
    }
    bool fixPressure() {
        if (pressure() <= P->regs) return true;
        Dag c = *this; c.listSchedule();
        if (c.pressure() <= P->regs) { *this = c; return true; }
        return false;
    }
    // emit with linear-scan register allocation
    bool emit(vector<array<int, 4>>& out) const {
        int n = N.size(); vector<int> last(n, -1);
        for (int i = 0; i < n; i++) if (N[i].op) { last[N[i].a] = max(last[N[i].a], i); last[N[i].b] = max(last[N[i].b], i); }
        vector<int> reg(n, -1); vector<int> occ(P->regs, -1);
        // start values sit in registers 0..k-1 by original position
        for (int k = 0; k < (int)P->start.size(); k++) {
            int id = idx.at(P->start[k]);
            if (reg[id] < 0) { reg[id] = k; occ[k] = id; }
        }
        for (int i = 0; i < ks; i++) if (last[i] < 0 && reg[i] >= 0) { occ[reg[i]] = -1; }
        out.clear();
        for (int i = ks; i < n; i++) {
            int a = N[i].a, b = N[i].b; int ra = reg[a], rb = reg[b];
            if (ra < 0 || rb < 0 || occ[ra] != a || occ[rb] != b) return false;
            if (last[a] == i) occ[ra] = -1;
            if (last[b] == i) occ[rb] = -1;
            int d = -1;
            for (int r = 0; r < P->regs; r++) if (occ[r] < 0) { d = r; break; }
            if (d < 0) return false;
            out.push_back({OPC[N[i].op], ra, rb, d});
            reg[i] = d; occ[d] = i;
            if (last[i] <= i) occ[d] = -1;
        }
        return true;
    }
};

// ---------------- LNS ----------------
struct LNS {
    const Puzzle& P; Dag G; Searcher S; double eqProb = 0.0; int deep = 0; bool deepNow = false;
    long long rejP = 0, rejB = 0, helperAcc = 0;
    long long evals = 0, accepts = 0;
    LNS(const Puzzle& p) : P(p) {}

    // apply: keep nodes not in R (by mask), add new steps; return new dag (unchecked)
    bool build(const vector<char>& inR, const vector<Step>& steps, const vector<double>& stepPos, Dag& out) {
        out.P = &P; out.ks = G.ks; out.N.clear();
        unordered_map<u64, int> m;
        int n = G.N.size();
        // nodes kept, operands resolved by value later
        struct Tmp { u64 v; int op; u64 a, b; double pos; };
        vector<Tmp> all;
        for (int i = 0; i < n; i++) if (!inR[i]) {
            auto& x = G.N[i];
            all.push_back({x.v, x.op, x.op ? G.N[x.a].v : 0, x.op ? G.N[x.b].v : 0, x.op ? x.pos : -1e9 + i});
        }
        for (size_t s = 0; s < steps.size(); s++) all.push_back({steps[s].r, steps[s].op, steps[s].a, steps[s].b, stepPos[s]});
        // starts first (they are kept), then others; dedupe by value
        for (auto& t : all) {
            if (m.count(t.v)) continue;
            m[t.v] = out.N.size(); out.N.push_back({t.v, t.op, -1, -1, t.pos});
        }
        // second pass: operands
        unordered_map<u64, const Tmp*> def;
        for (auto& t : all) if (!def.count(t.v)) def[t.v] = &t;
        for (auto& x : out.N) {
            if (!x.op) continue;
            const Tmp* t = def[x.v];
            auto ia = m.find(t->a), ib = m.find(t->b);
            if (ia == m.end() || ib == m.end()) return false;
            x.a = ia->second; x.b = ib->second;
        }
        // topological sort (detect cycles)
        int nn = out.N.size(); vector<vector<int>> us(nn); vector<int> indeg(nn, 0);
        for (int i = 0; i < nn; i++) if (out.N[i].op) { us[out.N[i].a].push_back(i); indeg[i]++; if (out.N[i].b != out.N[i].a) { us[out.N[i].b].push_back(i); indeg[i]++; } }
        priority_queue<pair<double, int>, vector<pair<double, int>>, greater<pair<double, int>>> pq;
        for (int i = 0; i < nn; i++) if (!indeg[i]) pq.push({out.N[i].op ? out.N[i].pos : -1e9 + i, i});
        vector<int> ord;
        while (!pq.empty()) { int x = pq.top().second; pq.pop(); ord.push_back(x); for (int y : us[x]) if (--indeg[y] == 0) pq.push({out.N[y].pos, y}); }
        if ((int)ord.size() != nn) return false;
        // starts must come first: they have no operands and pos -1e9, so they do
        out.permute(ord);
        out.clean();
        return out.covers();
    }

    // structures for the current dag
    int n = 0, nt = 0;
    vector<u64> ownMask;      // bitmask of targets depending on node
    vector<int> tnode;        // target index -> node
    vector<vector<int>> users;
    vector<int> idom; vector<int> domSize;
    vector<int> useCount;

    void analyse() {
        n = G.N.size();
        users.assign(n, {}); useCount.assign(n, 0);
        for (int i = 0; i < n; i++) if (G.N[i].op) { users[G.N[i].a].push_back(i); if (G.N[i].b != G.N[i].a) users[G.N[i].b].push_back(i); useCount[G.N[i].a]++; useCount[G.N[i].b]++; }
        tnode.clear();
        vector<char> isT(n, 0);
        for (u64 t : P.targets) { int id = G.idx.at(t); if (G.N[id].op && !isT[id]) { isT[id] = 1; tnode.push_back(id); } }
        nt = tnode.size();
        ownMask.assign(n, 0);
        for (int k = 0; k < nt; k++) ownMask[tnode[k]] |= 1ULL << k;
        for (int i = n - 1; i >= 0; i--) if (G.N[i].op) { ownMask[G.N[i].a] |= ownMask[i]; ownMask[G.N[i].b] |= ownMask[i]; }
        // dominators of the reversed dag (root -> target nodes -> operands)
        const int ROOT = n; idom.assign(n, -2); vector<int> depth(n + 1, 0);
        auto lca = [&](int a, int b) {
            while (a != b) {
                if (a == ROOT || b == ROOT) return ROOT;
                if (depth[a] < depth[b]) swap(a, b);
                a = idom[a];
            }
            return a;
        };
        for (int x = n - 1; x >= 0; x--) {
            int d = -2;
            if (isT[x]) d = ROOT;
            for (int u : users[x]) { if (idom[u] == -2) continue; d = (d == -2) ? u : lca(d, u); }
            if (d == -2) continue;
            idom[x] = d; depth[x] = (d == ROOT) ? 1 : depth[d] + 1;
        }
        domSize.assign(n, 0);
        for (int x = 0; x < n; x++) {
            if (!G.N[x].op || idom[x] == -2) continue;
            int y = x;
            while (y != ROOT && y >= 0) { domSize[y]++; y = idom[y]; }
        }
    }
    bool dominated(int x, int v) const {  // is x in the dominator subtree of v
        int y = x;
        while (y >= 0 && y != n) { if (y == v) return true; y = idom[y]; }
        return false;
    }

    // pool ordering: most used values first (used by the depth-4 stream)
    vector<u64> makePool(const vector<char>& excl) {
        vector<pair<int, int>> v;
        for (int i = 0; i < n; i++) if (!excl[i]) v.push_back({-(useCount[i] * 4 + (G.N[i].op ? 0 : 8) + (G.N[i].v < (1ULL << 20) ? 2 : 0)), i});
        sort(v.begin(), v.end());
        vector<u64> p; for (auto& x : v) p.push_back(G.N[x.second].v);
        return p;
    }

    // try to rebuild the values in Q (in order) given removal set R; budget = |R| - 1 (or |R| for equal)
    // returns new dag in out if success
    bool tryMove(const vector<char>& inR, const vector<int>& Q, int Rsize, bool allowEq, Dag& out, int& newCount) {
        evals++;
        int budget = Rsize - (allowEq ? 0 : 1);
        if (budget < (int)Q.size()) return false;
        // pool: nodes not in R, and not descendants of any Q node (Q nodes are in R; their descendants outside R use them)
        vector<char> excl = inR;
        // descendants of Q nodes cannot be operands (cycle)
        {
            vector<int> st(Q.begin(), Q.end());
            while (!st.empty()) { int x = st.back(); st.pop_back(); for (int u : users[x]) if (!excl[u]) { excl[u] = 1; st.push_back(u); } }
        }
        vector<u64> pool = makePool(excl);
        S.deep = deepNow; S.setPool(pool, P.L);
        vector<Step> steps, part; vector<double> pos;
        int used = 0;
        for (size_t qi = 0; qi < Q.size(); qi++) {
            int q = Q[qi];
            int left = Q.size() - qi - 1;
            int c = S.find(G.N[q].v, budget - used - left, part);
            if (c < 0) return false;
            double p0 = G.N[q].pos;
            for (size_t s = 0; s < part.size(); s++) {
                steps.push_back(part[s]); pos.push_back(p0 - 0.5 + 0.4 * (s + 1) / (part.size() + 1));
                if (s + 1 < part.size() || qi + 1 < Q.size()) S.extendPool(part[s].r);
            }
            if (qi + 1 < Q.size() && !part.empty()) S.extendPool(G.N[q].v);
            used += c;
        }
        if (!build(inR, steps, pos, out)) { rejB++; return false; }
        newCount = out.count();
        if (newCount > G.count() || (newCount == G.count() && !allowEq)) return false;
        if (!out.fixPressure()) { rejP++; return false; }
        return true;
    }


    // move: insert one shared helper h (one op over the pool) that lets >= 2 targets be rebuilt cheaply
    struct HC { int t; int cost; Step s1, s2; };
    bool helperMove(double deadline) {
        evals++;
        // private sets per target
        vector<int> rsT(nt, 0);
        vector<char> none(n, 0);
        for (int x = G.ks; x < n; x++) { u64 m = ownMask[x]; if (m && (m & (m - 1)) == 0) rsT[__builtin_ctzll(m)]++; }
        vector<u64> pool = makePool(none);
        S.deep = false; S.setPool(pool, P.L);
        unordered_map<u64, vector<HC>> cand;
        Inv iv[6], iv2[6];
        size_t np = S.pool.size(), K = min(np, (size_t)S.K4);
        for (int k = 0; k < nt; k++) {
            if (rsT[k] < 2) continue;
            if (now() > deadline) return false;
            int t = tnode[k]; u64 T = G.N[t].v; u64 bit = 1ULL << k;
            int hits = 0;
            for (size_t i = 0; i < np && hits < 4000; i++) {
                u64 x = S.pool[i]; int xi = G.idx.at(x); if (ownMask[xi] == bit) continue;
                int c = inverses(T, x, P.L, iv);
                for (int q = 0; q < c; q++) {
                    u64 w1 = iv[q].w; if (S.inPool(w1)) continue;
                    int u = S.inF1(w1);
                    if (u >= 0) { cand[w1].push_back({k, 1, mk(iv[q], x, T), {0, 0, 0, 0}}); hits++; continue; }
                    if (rsT[k] < 3) continue;
                    for (size_t j = 0; j < K; j++) {
                        u64 y = S.pool[j]; int yi = G.idx.at(y); if (ownMask[yi] == bit) continue;
                        int c2 = inverses(w1, y, P.L, iv2);
                        for (int q2 = 0; q2 < c2; q2++) {
                            u64 h = iv2[q2].w; if (S.inPool(h)) continue;
                            if (S.inF1(h) >= 0) { cand[h].push_back({k, 2, mk(iv2[q2], y, w1), mk(iv[q], x, T)}); hits++; }
                        }
                    }
                }
            }
        }
        // score helpers
        struct Opt { int gain; u64 h; vector<HC> use; };
        vector<Opt> opts;
        for (auto& kv : cand) {
            int hid0 = S.inF1(kv.first); if (hid0 < 0) continue;
            Step hs0 = S.f1step(hid0);
            u64 pa = ownMask[G.idx.at(hs0.a)], pb = ownMask[G.idx.at(hs0.b)];
            u64 bad = 0;  // targets that privately own a parent of h
            if (pa && (pa & (pa - 1)) == 0) bad |= pa;
            if (pb && (pb & (pb - 1)) == 0) bad |= pb;
            map<int, HC> bestT;
            for (auto& c : kv.second) {
                if (bad >> c.t & 1) continue;
                auto it = bestT.find(c.t); if (it == bestT.end() || c.cost < it->second.cost) bestT[c.t] = c;
            }
            if (bestT.size() < 2) continue;
            int g = -1; vector<HC> use;
            for (auto& b : bestT) { int d = rsT[b.first] - b.second.cost; if (d > 0) { g += d; use.push_back(b.second); } }
            if (use.size() >= 2 && g > 0) opts.push_back({g, kv.first, use});
        }
        sort(opts.begin(), opts.end(), [](const Opt& a, const Opt& b) { return a.gain > b.gain; });
        if (getenv("LNSDBG")) { size_t tot = 0; for (auto& kv : cand) tot += kv.second.size(); cerr << "helper cand " << cand.size() << " hits " << tot << " opts " << opts.size() << " top " << (opts.empty() ? 0 : opts[0].gain) << "\n"; }
        for (size_t o = 0; o < opts.size() && o < 12; o++) {
            if (now() > deadline) return false;
            auto& op = opts[o];
            int hid = S.inF1(op.h); if (hid < 0) continue;
            Step hs = S.f1step(hid);
            vector<char> inR(n, 0); u64 m = 0;
            for (auto& c : op.use) m |= 1ULL << c.t;
            for (int x = G.ks; x < n; x++) { u64 om = ownMask[x]; if (om && (om & (om - 1)) == 0 && (om & m)) inR[x] = 1; }
            // the helper's parents must survive
            if (inR[G.idx.at(hs.a)] || inR[G.idx.at(hs.b)]) { if (getenv("LNSDBG")) cerr << " hpar\n"; continue; }
            vector<Step> steps{hs}; vector<double> pos{G.N[tnode[op.use[0].t]].pos - 0.7};
            for (auto& c : op.use) {
                double p0 = G.N[tnode[c.t]].pos;
                steps.push_back(c.s1); pos.push_back(p0 - 0.3);
                if (c.cost == 2) { steps.push_back(c.s2); pos.push_back(p0 - 0.2); }
            }
            Dag nd;
            if (!build(inR, steps, pos, nd)) { rejB++; continue; }
            if (getenv("LNSDBG")) cerr << " try gain " << op.gain << " use " << op.use.size() << " cnt " << nd.count() << " vs " << G.count() << "\n";
            if (nd.count() >= G.count()) continue;
            if (!nd.fixPressure()) { rejP++; continue; }
            G = nd; accepts++; helperAcc++;
            return true;
        }
        return false;
    }

    int run(double tlimit) {
        double t0 = now();
        Dag best = G; int bestCount = G.count();
        int stall = 0; int phase = 0;  // 0: depth<=3, 1: depth 4 on big neighbourhoods
        while (now() - t0 < tlimit) {
            analyse();
            deepNow = (phase == 1);
            struct Qry { vector<int> Q; u64 mask; int rs; double key; };
            vector<Qry> qs;
            int minRs = deepNow ? 5 : 2;
            bool eqRound = eqProb > 0 && stall > 0;
            for (int v = G.ks; v < n; v++) {
                if (domSize[v] < minRs && !(eqRound && !deepNow && domSize[v] >= 1)) continue;
                qs.push_back({{v}, 0, domSize[v], (double)domSize[v] + (rng() % 1000) * 1e-4});
            }
            {
                set<u64> seen;
                for (int v = G.ks; v < n; v++) {
                    u64 m = ownMask[v]; int pc = __builtin_popcountll(m);
                    if (pc < 2 || pc > 4 || seen.count(m)) continue;
                    seen.insert(m);
                    int rs = 0; for (int x = G.ks; x < n; x++) if ((ownMask[x] & ~m) == 0) rs++;
                    vector<int> Q; for (int k = 0; k < nt; k++) if (m >> k & 1) { int t = tnode[k]; if ((ownMask[t] & ~m) == 0) Q.push_back(t); }
                    if (Q.empty() || rs - (int)Q.size() < (deepNow ? 3 : 1)) continue;
                    qs.push_back({Q, m, rs, (double)rs / Q.size() + (rng() % 1000) * 1e-4});
                }
            }
            shuffle(qs.begin(), qs.end(), rng);
            stable_sort(qs.begin(), qs.end(), [](const Qry& a, const Qry& b) { return a.key > b.key; });
            bool improved = false, moved = false;
            for (auto& q : qs) {
                if (now() - t0 > tlimit) break;
                vector<char> inR(n, 0); int rs = 0;
                if (q.mask == 0) {
                    int v = q.Q[0];
                    for (int x = G.ks; x < n; x++) if (dominated(x, v)) { inR[x] = 1; rs++; }
                } else {
                    for (int x = G.ks; x < n; x++) if ((ownMask[x] & ~q.mask) == 0) { inR[x] = 1; rs++; }
                }
                bool eq = eqRound && !deepNow && (rng() % 1000) < eqProb * 1000;
                vector<int> Q = q.Q;
                int tries = Q.size() > 1 ? 2 : 1;
                for (int tr = 0; tr < tries; tr++) {
                    if (tr == 1) reverse(Q.begin(), Q.end());
                    Dag nd; int nc;
                    if (tryMove(inR, Q, rs, eq, nd, nc)) {
                        bool strict = nc < G.count();
                        G = nd; accepts++;
                        if (strict) improved = true; else moved = true;
                        break;
                    }
                }
                if (improved || moved) break;
            }
            if (G.count() < bestCount) { best = G; bestCount = G.count(); stall = 0; }
            if (!improved && !moved && phase == 0 && now() - t0 < tlimit) {
                if (helperMove(t0 + tlimit)) { improved = true; }
            }
            if (G.count() < bestCount) { best = G; bestCount = G.count(); stall = 0; }
            if (improved) { if (phase == 1) phase = 0; continue; }
            if (moved) { stall++; if (stall > 40) { G = best; if (deep && phase == 0) { phase = 1; stall = 0; } else break; } continue; }
            // nothing moved this round
            if (phase == 0 && eqProb > 0 && stall < 3) { stall++; continue; }
            G = best;
            if (deep && phase == 0) { phase = 1; stall = 0; continue; }
            break;
        }
        G = best;
        return bestCount;
    }
};

static bool readPuzzle(istream& in, Puzzle& p) {
    string tag; if (!(in >> tag)) return false;
    if (tag != "P") return false;
    int k, m; in >> p.id >> k; p.start.resize(k); for (auto& x : p.start) in >> x;
    in >> m; p.targets.resize(m); for (auto& x : p.targets) in >> x;
    int n; in >> p.L >> p.regs >> n; p.prog.resize(n);
    for (auto& x : p.prog) { string op; in >> op >> x[1] >> x[2] >> x[3]; x[0] = op[0]; }
    return true;
}

int main(int argc, char** argv) {
    double tper = 5; double eq = 0.0; int deep = 0; int K = 24; u64 seed = 1;
    for (int i = 1; i < argc; i++) {
        string a = argv[i];
        if (a == "--time") tper = atof(argv[++i]);
        else if (a == "--eq") eq = atof(argv[++i]);
        else if (a == "--deep") deep = atoi(argv[++i]);
        else if (a == "--K") K = atoi(argv[++i]);
        else if (a == "--seed") seed = atoll(argv[++i]);
    }
    rng.seed(seed);
    ios::sync_with_stdio(false);
    Puzzle p;
    while (readPuzzle(cin, p)) {
        LNS L(p); L.eqProb = eq; L.deep = deep; L.S.K4 = K;
        double t0 = now();
        if (!L.G.fromProgram(p)) { cerr << p.id << " parse-fail\n"; continue; }
        int n0 = p.prog.size();
        int c = L.run(tper);
        vector<array<int, 4>> out;
        if (!L.G.fixPressure() || !L.G.emit(out)) { cerr << p.id << " emit-fail\n"; continue; }
        cerr << p.id << " " << n0 << " -> " << out.size() << " evals " << L.evals << " acc " << L.accepts << " help " << L.helperAcc << " rejP " << L.rejP << " rejB " << L.rejB << " t " << fixed << setprecision(1) << now() - t0 << "\n";
        if ((int)out.size() < n0) {
            cout << "R " << p.id << " " << n0 << " " << out.size() << "\n";
            for (auto& x : out) cout << (char)x[0] << " " << x[1] << " " << x[2] << " " << x[3] << "\n";
            cout.flush();
        }
        (void)c;
    }
    return 0;
}