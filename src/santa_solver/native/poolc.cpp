// poolc.cpp: planted-pool recovery constructor (our own code).
// Grows a pool K of values (starts first). Each step adds the hidden value h in F1 = K (+) K (one op over K) that brings
// the most uncovered targets to one op (t = h op k, k in K). Targets that are one op away are taken at once.
// When no h helps any target, a two-helper construction (t = f op g, f, g in F1) is used, then a split encoder.
// Input lines: id lim ns nt starts... targets...   Output: JSON lines {"id":..,"program":[[op,i,j,d],..]}
// argv: [runs=8] [seed=1] [maxms per puzzle=4000]
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <vector>
#include <string>
#include <algorithm>
#include <iostream>
#include <chrono>
#include <functional>
#include <climits>
using namespace std;
typedef uint64_t u64; typedef __uint128_t u128;

struct HM {
    vector<u64> k; vector<int> v; u64 mask = 0; size_t cnt = 0;
    void init(int lg) { k.assign(1ull << lg, 0); v.assign(1ull << lg, -1); mask = (1ull << lg) - 1; cnt = 0; }
    static inline u64 hh(u64 x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdULL; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ULL; x ^= x >> 33; return x; }
    inline int get(u64 x) const { u64 i = hh(x) & mask; while (k[i]) { if (k[i] == x) return v[i]; i = (i + 1) & mask; } return -1; }
    bool put(u64 x, int val) {
        if ((cnt + 1) * 2 > k.size()) grow();
        u64 i = hh(x) & mask;
        while (k[i]) { if (k[i] == x) return false; i = (i + 1) & mask; }
        k[i] = x; v[i] = val; cnt++; return true;
    }
    void set(u64 x, int val) { u64 i = hh(x) & mask; while (k[i]) { if (k[i] == x) { v[i] = val; return; } i = (i + 1) & mask; } put(x, val); }
    void grow() {
        vector<u64> ok = k; vector<int> ov = v; int lg = 0; while ((1ull << lg) < ok.size()) lg++;
        init(lg + 1); for (size_t i = 0; i < ok.size(); i++) if (ok[i]) put(ok[i], ov[i]);
    }
};

static inline bool app(int op, u64 a, u64 b, u64 lim, u64 &out) {
    switch (op) {
        case 0: out = a + b; return out <= lim;
        case 1: if (a <= b) return false; out = a - b; return true;
        case 2: { u128 p = (u128)a * b; if (p > lim) return false; out = (u64)p; return true; }
        default: if (b < 2 || a % b) return false; out = a / b; return true;
    }
}

struct Node { u64 v; int op, a, b; };
struct Cand { u64 v; int op, a, b; };   // a, b index nodes
struct R1E { u64 u; int t, op, k, next; }; // t = u op k  (k = -1: t = u op u)

struct Solver {
    u64 lim; vector<u64> starts, targets; u64 rng = 88172645463325252ULL;
    vector<Node> N; HM K;                 // value -> node index
    vector<Cand> F; HM FM;                // one-op values over K
    vector<R1E> R; HM RH;                 // R1 entries, head per key u
    vector<char> live; int nlive = 0; HM TM;  // target value -> target index
    int lastGain = 0; long ph[5] = {0, 0, 0, 0, 0};
    double W = 1.0, JIT = 0.3, PSKIP = 0.3;
    double urand() { return (rnd() >> 11) * (1.0 / 9007199254740992.0); }
    double W2 = 0.0, EA = 0.6, EB = 5.3;
    int hits2(u64 P) {  // live targets t with t = (P op k1) op k2, k1, k2 in K (P would bring them to two ops)
        if (W2 <= 0) return 0;
        static vector<int> seen; seen.assign(targets.size(), 0); int c = 0;
        for (size_t j = 0; j < N.size(); j++) {
            u64 x = N[j].v, w[5]; int nw = 0;
            if (P + x <= lim) w[nw++] = P + x;
            if (P > x) w[nw++] = P - x; else if (x > P) w[nw++] = x - P;
            u128 pr = (u128)P * x; if (x >= 2 && pr <= lim) w[nw++] = (u64)pr;
            if (x >= 2 && P % x == 0) w[nw++] = P / x;
            for (int q = 0; q < nw; q++) {
                int h = RH.get(w[q]);
                while (h >= 0) { int t = R[h].t; if (live[t] && !seen[t]) { seen[t] = 1; c++; } h = R[h].next; }
            }
        }
        return c;
    }
    int hits(u64 u) {   // live targets with an R1 entry keyed u (t = u op k): u would make them one op away
        int h = RH.get(u), c = 0, lt = -1;
        while (h >= 0) { if (live[R[h].t] && R[h].t != lt) { c++; lt = R[h].t; } h = R[h].next; }
        return c;
    }
    u64 rnd() { rng ^= rng << 7; rng ^= rng >> 9; return rng; }

    void addF(u64 v, int op, int a, int b) {
        if (v < 2 || v > lim || K.get(v) >= 0) return;
        if (FM.get(v) >= 0) return;
        F.push_back({v, op, a, b}); FM.put(v, (int)F.size() - 1);
    }
    void addR(u64 u, int t, int op, int k) {
        if (u < 2 || u > lim) return;
        int h = RH.get(u);
        R.push_back({u, t, op, k, h}); RH.set(u, (int)R.size() - 1);
    }
    void r1_for(int t, int k) { // entries u with targets[t] = u op N[k]
        u64 T = targets[t], x = N[k].v, u;
        if (T > x) addR(T - x, t, 0, k);                  // t = u + x
        if (T + x <= lim) addR(T + x, t, 1, k);           // t = u - x
        if (x > T) addR(x - T, t, 5, k);                  // t = x - u
        if (x >= 2 && T % x == 0) addR(T / x, t, 2, k);   // t = u * x
        if (x >= 2 && app(2, T, x, lim, u)) addR(u, t, 3, k); // t = u / x
        if (T >= 2 && x % T == 0) addR(x / T, t, 6, k);   // t = x / u
    }
    int addN(u64 v, int op, int a, int b) {
        int id = (int)N.size(); N.push_back({v, op, a, b}); K.put(v, id);
        for (int j = 0; j <= id; j++) {
            u64 x = N[j].v, r;
            if (app(0, v, x, lim, r)) addF(r, 0, id, j);
            if (v > x) addF(v - x, 1, id, j); else if (x > v) addF(x - v, 1, j, id);
            if (app(2, v, x, lim, r)) addF(r, 2, id, j);
            if (x >= 2 && v % x == 0) addF(v / x, 3, id, j);
            if (v >= 2 && x % v == 0) addF(x / v, 3, j, id);
        }
        int ti = TM.get(v);
        if (ti >= 0 && live[ti]) { live[ti] = 0; nlive--; }
        for (int t = 0; t < (int)targets.size(); t++) if (live[t]) r1_for(t, id);
        return id;
    }
    int addCand(u64 v) { // v in F1 -> node
        int k = K.get(v); if (k >= 0) return k;
        int f = FM.get(v); const Cand &c = F[f];
        return addN(v, c.op, c.a, c.b);
    }
    void freeCovers() {
        bool any = true;
        while (any) {
            any = false;
            for (int t = 0; t < (int)targets.size(); t++)
                if (live[t] && FM.get(targets[t]) >= 0) { addCand(targets[t]); any = true; }
        }
    }
    bool inF(u64 v) const { return v >= 2 && v <= lim && FM.get(v) >= 0 && K.get(v) < 0; }
    // build u via helper option: return true if built
    bool bestHelper() {
        // count distinct live targets per key u in F1 \ K
        vector<pair<u64, int>> pr; pr.reserve(R.size() / 4);
        for (const R1E &e : R) if (live[e.t] && inF(e.u)) pr.push_back({e.u, e.t});
        if (pr.empty()) return false;
        sort(pr.begin(), pr.end()); pr.erase(unique(pr.begin(), pr.end()), pr.end());
        u64 bu = 0; int bc = 0; u64 bkey = 0;
        for (size_t i = 0; i < pr.size();) {
            size_t j = i; while (j < pr.size() && pr[j].first == pr[i].first) j++;
            int c = (int)(j - i); u64 key = rnd();
            if (c > bc || (c == bc && key < bkey)) { bc = c; bu = pr[i].first; bkey = key; }
            i = j;
        }
        lastGain = bc; addCand(bu); freeCovers(); return true;
    }
    // collision hub: a value u (not in K, not in F1) that is a virtual parent of >= 2 live targets; build it with the split encoder
    double HUB = 0.0;
    bool collisionHub() {
        if (HUB <= 0) return false;
        vector<pair<u64, int>> pr; pr.reserve(R.size() / 4);
        for (const R1E &e : R) if (live[e.t] && e.u > 64 && K.get(e.u) < 0) pr.push_back({e.u, e.t});
        if (pr.empty()) return false;
        sort(pr.begin(), pr.end()); pr.erase(unique(pr.begin(), pr.end()), pr.end());
        u64 bu = 0; double bs = 0;
        for (size_t i = 0; i < pr.size();) {
            size_t j = i; while (j < pr.size() && pr[j].first == pr[i].first) j++;
            int c = (int)(j - i);
            if (c >= 2) {
                double sv = 0; for (size_t q = i; q < j; q++) sv += est(targets[pr[q].second]) - 1;
                double g = sv - est(pr[i].first) * HUB - (c - 1) * 0.0 + 0.3 * urand();
                if (g > bs) { bs = g; bu = pr[i].first; }
            }
            i = j;
        }
        if (!bu) return false;
        build(bu); freeCovers(); return true;
    }
    // t = f op g with f, g in F1 (3 ops)
    bool twoHelpers(int t) {
        u64 T = targets[t];
        size_t n = F.size(); size_t off = rnd() % (n ? n : 1);
        for (size_t ii = 0; ii < n; ii++) {
            const Cand &c = F[(ii + off) % n]; u64 f = c.v;
            if (K.get(f) >= 0) continue;
            u64 g[4]; int ng = 0;
            if (T > f) g[ng++] = T - f;
            if (f > T) g[ng++] = f - T;
            if (T % f == 0) g[ng++] = T / f;
            u64 w; if (app(2, T, f, lim, w)) g[ng++] = w;
            for (int q = 0; q < ng; q++) if (g[q] != f && inF(g[q])) {
                addCand(f); addCand(g[q]); freeCovers();
                return true;
            }
        }
        return false;
    }
    double est(u64 v) {
        if (K.get(v) >= 0) return 0;
        if (FM.get(v) >= 0) return 1;
        double b = log2((double)v);
        return max(2.0, EA + b / EB);
    }
    // split encoder: build x (recursively); adds nodes
    void build(u64 x, int depth = 0) {
        if (K.get(x) >= 0) return;
        if (x == 1) { addN(1, 3, 0, 0); return; }
        if (FM.get(x) >= 0) { addCand(x); return; }
        // two-op: x = u op k with u in F1
        for (int k = (int)N.size() - 1; k >= 0; k--) {
            u64 kv = N[k].v, u;
            u64 cs[6]; int nc = 0;
            if (x > kv) cs[nc++] = x - kv;
            if (x + kv <= lim) cs[nc++] = x + kv;
            if (kv > x) cs[nc++] = kv - x;
            if (kv >= 2 && x % kv == 0) cs[nc++] = x / kv;
            if (kv >= 2 && app(2, x, kv, lim, u)) cs[nc++] = u;
            if (x >= 2 && kv % x == 0) cs[nc++] = kv / x;
            for (int q = 0; q < nc; q++) if (inF(cs[q])) { addCand(cs[q]); if (K.get(x) < 0) { if (FM.get(x) >= 0) addCand(x); } if (K.get(x) >= 0) return; }
        }
        // split x = q*B + r or q*B - r or B +- r, B in K or F1
        double best = 1e18; u64 bB = 0, bq = 0, br = 0; int bmode = -1;
        auto consider = [&](u64 B, double cB) {
            if (B < 2 || B > x + (x >> 1)) return;
            if (B <= x) {
                u64 q = x / B, r = x - q * B;
                if (q >= 2) {
                    double c = cB + 1 + (q == 1 ? 0 : est(q)) + (r ? 1 + est(r) : 0) + JIT * urand();
                    if (W > 0 && c < best + 3) c -= W * min(3, hits(q * B) + (est(q) > 1 ? hits(q) : 0) + (r && est(r) > 1 ? hits(r) : 0));
                    if (W2 > 0 && c < best + 1 && K.get(q * B) < 0) c -= W2 * min(4, hits2(q * B));
                    if (c < best) { best = c; bB = B; bq = q; br = r; bmode = 0; }
                    u128 p = (u128)(q + 1) * B;
                    if (p <= lim) { u64 r2 = (u64)p - x; double c2 = cB + 2 + est(q + 1) + est(r2) + JIT * urand();
                        if (W > 0 && c2 < best + 3) c2 -= W * min(3, hits((u64)p) + (est(q + 1) > 1 ? hits(q + 1) : 0) + (est(r2) > 1 ? hits(r2) : 0));
                        if (W2 > 0 && c2 < best + 1 && K.get((u64)p) < 0) c2 -= W2 * min(4, hits2((u64)p));
                        if (c2 < best) { best = c2; bB = B; bq = q + 1; br = r2; bmode = 1; } }
                } else {
                    double c = cB + (r ? 1 + est(r) : 0) + JIT * urand();
                    if (r && c < best) { best = c; bB = B; bq = 1; br = r; bmode = 2; }
                }
            } else {
                u64 r = B - x; double c = cB + 1 + est(r) + JIT * urand();
                if (c < best) { best = c; bB = B; bq = 1; br = r; bmode = 3; }
            }
        };
        for (auto &n : N) consider(n.v, 0);
        for (auto &c : F) if (K.get(c.v) < 0) consider(c.v, 1);
        if (bmode < 0) { // fall back to halving
            build(x / 2, depth + 1); build(x - x / 2, depth + 1);
            u64 a = x / 2, b = x - a; int ia = K.get(a), ib = K.get(b); addN(x, 0, ia, ib); return;
        }
        build(bB, depth + 1);
        if (bmode == 0 || bmode == 1) {
            build(bq, depth + 1);
            u64 P = bB * bq; int iP = K.get(P);
            if (iP < 0) iP = addN(P, 2, K.get(bB), K.get(bq));
            if (br) { build(br, depth + 1); if (K.get(x) < 0) addN(x, bmode == 0 ? 0 : 1, iP, K.get(br)); }
        } else {
            build(br, depth + 1);
            if (K.get(x) < 0) addN(x, bmode == 2 ? 0 : 1, K.get(bB), K.get(br));
        }
    }
    void run() {
        K.init(10); FM.init(14); RH.init(14); TM.init(8);
        live.assign(targets.size(), 1); nlive = (int)targets.size();
        for (int t = 0; t < (int)targets.size(); t++) TM.put(targets[t], t);
        for (u64 s : starts) addN(s, -1, -1, -1);
        for (int t = 0; t < (int)targets.size(); t++) if (live[t]) {   // t = u+u, u*u
            u64 T = targets[t];
            if (T % 2 == 0) addR(T / 2, t, 7, -1);
            u64 s = (u64)sqrtl((long double)T); while (s * s > T) s--; while ((s + 1) * (s + 1) <= T) s++;
            if (s * s == T) addR(s, t, 8, -1);
        }
        freeCovers();
        ph[4] += N.size();
        while (nlive > 0) {
            size_t n0 = N.size();
            if (bestHelper()) { ph[lastGain >= 2 ? 0 : 1] += N.size() - n0; continue; }
            if (collisionHub()) { ph[2] += N.size() - n0; continue; }
            // smallest live target first
            vector<int> order;
            for (int t = 0; t < (int)targets.size(); t++) if (live[t]) order.push_back(t);
            sort(order.begin(), order.end(), [&](int a, int b) { return targets[a] < targets[b]; });
            bool done = false;
            for (int t : order) if (twoHelpers(t)) { done = true; break; }
            if (done) { ph[2] += N.size() - n0; continue; }
            int pick = 0; while (pick + 1 < (int)order.size() && urand() < PSKIP) pick++;
            build(targets[order[pick]]); freeCovers(); ph[3] += N.size() - n0;
        }
    }
    // emit: prune to ancestors of first producers, DFS schedule, linear-scan registers
    bool emit(vector<array<int, 4>> &prog) {
        int n = (int)N.size(), ns = (int)starts.size();
        vector<int> first(targets.size(), -1);
        for (int i = 0; i < n; i++) { int t = TM.get(N[i].v); if (t >= 0 && first[t] < 0) first[t] = i; }
        // schedule: in node order, but each kept node is emitted right before its first kept user (as late as possible)
        vector<int> order; vector<char> done(n, 0);
        for (int i = 0; i < ns; i++) done[i] = 1;
        vector<int> tf; for (int f : first) if (f >= 0) tf.push_back(f);
        sort(tf.begin(), tf.end()); tf.erase(unique(tf.begin(), tf.end()), tf.end());
        for (int f : tf) {
            vector<int> stk{f};
            while (!stk.empty()) {
                int x = stk.back();
                if (done[x]) { stk.pop_back(); continue; }
                int a = N[x].a, b = N[x].b;
                if (!done[a] || !done[b]) { if (!done[b]) stk.push_back(b); if (!done[a]) stk.push_back(a); continue; }
                done[x] = 1; order.push_back(x); stk.pop_back();
            }
        }
        // Belady register allocation with rematerialization of evicted values
        int m = (int)order.size();
        vector<vector<int>> uses(n);
        for (int p = 0; p < m; p++) { int x = order[p]; uses[N[x].a].push_back(p); if (N[x].b != N[x].a) uses[N[x].b].push_back(p); }
        vector<int> up(n, 0), reg(n, -1), holder(48, -1);
        for (int i = 0; i < ns; i++) { reg[i] = i; holder[i] = i; }
        int cur = 0;
        auto nextUse = [&](int x) { while (up[x] < (int)uses[x].size() && uses[x][up[x]] < cur) up[x]++; return up[x] < (int)uses[x].size() ? uses[x][up[x]] : INT32_MAX; };
        auto alloc = [&](const vector<int> &prot) -> int {
            int best = -1, bnu = -1;
            for (int r = 0; r < 48; r++) {
                int h = holder[r]; if (h < 0) return r;
                if (h < ns || find(prot.begin(), prot.end(), h) != prot.end()) continue;
                int nu = nextUse(h);
                if (nu == INT32_MAX) { reg[h] = -1; holder[r] = -1; return r; }
                if (h < ns) continue;
                if (nu > bnu) { bnu = nu; best = r; }
            }
            if (best < 0) return -1;
            reg[holder[best]] = -1; holder[best] = -1; return best;
        };
        prog.clear(); int guard = 0;
        std::function<int(int, vector<int> &)> ensure = [&](int x, vector<int> &prot) -> int {
            if (reg[x] >= 0) return reg[x];
            if (x < ns || ++guard > 20000) return -1;
            int a = N[x].a, b = N[x].b;
            if (ensure(a, prot) < 0) return -1;
            prot.push_back(a);
            if (ensure(b, prot) < 0) return -1;
            prot.push_back(b);
            int d = alloc(prot); prot.pop_back(); prot.pop_back();
            if (d < 0) return -1;
            prog.push_back({N[x].op, reg[a], reg[b], d}); reg[x] = d; holder[d] = x; return d;
        };
        for (int p = 0; p < m; p++) {
            int x = order[p], a = N[x].a, b = N[x].b;
            cur = p; vector<int> prot;
            if (ensure(a, prot) < 0) return false;
            prot.push_back(a);
            if (ensure(b, prot) < 0) return false;
            int ra = reg[a], rb = reg[b];
            cur = p + 1; prot.clear();
            int d = alloc(prot); if (d < 0) return false;
            prog.push_back({N[x].op, ra, rb, d}); reg[x] = d; holder[d] = x;
        }
        return true;
    }
};

int main(int argc, char **argv) {
    int runs = argc > 1 ? atoi(argv[1]) : 8; u64 seed = argc > 2 ? strtoull(argv[2], 0, 10) : 1;
    double maxms = argc > 3 ? atof(argv[3]) : 4000;
    double W = argc > 4 ? atof(argv[4]) : 1.0, JIT = argc > 5 ? atof(argv[5]) : 0.3, PSKIP = argc > 6 ? atof(argv[6]) : 0.3, W2 = argc > 7 ? atof(argv[7]) : 0.0;
    double EA = argc > 8 ? atof(argv[8]) : 0.6, EB = argc > 9 ? atof(argv[9]) : 5.3, HUB = argc > 10 ? atof(argv[10]) : 0.0;
    string id; u64 lim; int ns, nt;
    while (cin >> id >> lim >> ns >> nt) {
        vector<u64> s(ns), t(nt);
        for (auto &x : s) cin >> x;
        for (auto &x : t) cin >> x;
        vector<array<int, 4>> best; bool have = false;
        auto t0 = chrono::steady_clock::now();
        for (int r = 0; r < runs; r++) {
            Solver S; S.lim = lim; S.starts = s; S.W = W; S.JIT = JIT; S.PSKIP = PSKIP; S.W2 = W2; S.EA = EA; S.EB = EB; S.HUB = HUB;
            if (r == 0) { S.JIT = 0; S.PSKIP = 0; }
            for (u64 x : t) { bool in = false; for (u64 y : s) if (x == y) in = true; if (!in) S.targets.push_back(x); }
            S.rng ^= (seed * 1000003ULL + r * 7919ULL + 1) * 0x9E3779B97F4A7C15ULL; if (!S.rng) S.rng = 1;
            S.run();
            vector<array<int, 4>> prog;
            bool ok = S.emit(prog);
            if (!ok) fprintf(stderr, "%s run %d emit failed (%zu nodes)\n", id.c_str(), r, S.N.size());
            if (ok && (!have || prog.size() < best.size())) { best = prog; have = true; }
            if (getenv("POOLC_STATS")) fprintf(stderr, "STAT %s run %d prog %zu nodes %zu free %ld helper2 %ld helper1 %ld two %ld build %ld\n", id.c_str(), r, prog.size(), S.N.size(), S.ph[4], S.ph[0], S.ph[1], S.ph[2], S.ph[3]);
            double ms = chrono::duration<double, milli>(chrono::steady_clock::now() - t0).count();
            if (ms > maxms) break;
        }
        printf("{\"id\":\"%s\",\"program\":[", id.c_str());
        for (size_t i = 0; i < best.size(); i++) printf("%s[\"%c\",%d,%d,%d]", i ? "," : "", "+-*/"[best[i][0]], best[i][1], best[i][2], best[i][3]);
        printf("]}\n"); fflush(stdout);
    }
}