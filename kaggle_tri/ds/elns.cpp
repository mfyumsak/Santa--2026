// elns.cpp - value-graph LNS with register-aware refit and bounded worse moves.
// Search idea follows viktorbarbarich's public Kaggle notebook "value-graph lns in c++" (Apache-2.0):
// drop a value with its private cone, re-derive with <=2 new values per broken value (meet in the middle),
// keep results that are not longer (plateau walk).
// Additions here: (1) when a candidate needs more than 48 live values, re-schedule the same derivation DAG
// with randomized register-pressure list schedulers (forward and reverse) before rejecting it;
// (2) optional +1 moves with reset to the best program; (3) threads.
// I/O: opt/vio.py text format.
//   in : "pid L ns nT n" / starts / targets / n lines "op a b c"
//   out: "pid n" / n lines "op a b c" (value level, in an order that fits 48 registers), only if shorter.
// Args: secs_per_puzzle seed threads
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;
typedef __int128 LL;

static int REGS = 48;
static double PW = getenv("PW") ? atof(getenv("PW")) : 0.0;     // prob. of a +1 move
static int DEV = getenv("DEV") ? atoi(getenv("DEV")) : 1;        // max length above best
static long RESET = getenv("RESET") ? atol(getenv("RESET")) : 20000;
static int REFIT = getenv("REFIT") ? atoi(getenv("REFIT")) : 12;  // scheduler tries per candidate
static int VERB = getenv("VERB") ? atoi(getenv("VERB")) : 0;

struct HSet {
    vector<ll> t; int mask; vector<int> log;
    HSet(int cap = 2048) { int s = 1; while (s < cap * 2) s <<= 1; t.assign(s, 0); mask = s - 1; }
    static inline unsigned h(ll x) { unsigned long long z = (unsigned long long)x * 0x9E3779B97F4A7C15ULL; return (unsigned)(z >> 32); }
    inline bool has(ll x) const { int i = h(x) & mask; while (t[i]) { if (t[i] == x) return true; i = (i + 1) & mask; } return false; }
    inline void add(ll x) { int i = h(x) & mask; while (t[i]) { if (t[i] == x) return; i = (i + 1) & mask; } t[i] = x; log.push_back(i); }
    void rollback(size_t m) { while (log.size() > m) { t[log.back()] = 0; log.pop_back(); } }
};

struct Built { vector<ll> vals; vector<char> op; vector<int> a, b; };

struct Solver {
    string id; ll LIM; vector<ll> S, T; HSet tset; vector<ll> V; mt19937_64 rng; vector<array<ll,3>> D0; vector<char> O0;
    HSet P1{1 << 18};
    long st_it = 0, st_side = 0, st_gain = 0, st_peakrej = 0, st_refit = 0, st_worse = 0, st_reset = 0;

    inline bool derivable(ll x, const vector<ll>& D, const HSet& hs) const {
        for (ll a : D) {
            if (a < x) { if (hs.has(x - a)) return true; }
            else if (a > x) { if (hs.has(a - x)) return true; }
            if (x % a == 0 && hs.has(x / a)) return true;
            if ((LL)a * x <= LIM && hs.has(a * x)) return true;
        }
        return false;
    }
    bool derive(ll x, const vector<ll>& D, const HSet& hs, char& op, ll& p, ll& q) const {
        for (ll a : D) {
            if (a < x && hs.has(x - a)) { op = '+'; p = a; q = x - a; return true; }
            if (a > x && hs.has(a - x)) { op = '-'; p = a; q = a - x; return true; }
            if (x % a == 0 && hs.has(x / a)) { op = '*'; p = a; q = x / a; return true; }
            if ((LL)a * x <= LIM && hs.has(a * x)) { op = '/'; p = a * x; q = a; return true; }
        }
        return false;
    }
    bool order_values(const vector<ll>& vals, const vector<double>& prio, vector<ll>& order) const {
        vector<ll> D(S.begin(), S.end()); HSet hs(1024); for (ll s : S) hs.add(s);
        vector<int> idx(vals.size()); iota(idx.begin(), idx.end(), 0);
        sort(idx.begin(), idx.end(), [&](int a, int b) { return prio[a] < prio[b]; });
        vector<char> done(vals.size(), 0); order.clear();
        size_t cnt = 0, start = 0;
        while (cnt < vals.size()) {
            bool prog = false;
            while (start < idx.size() && done[idx[start]]) start++;
            for (size_t z = start; z < idx.size(); z++) {
                int i = idx[z]; if (done[i]) continue;
                if (hs.has(vals[i])) { done[i] = 1; cnt++; prog = true; break; }
                if (derivable(vals[i], D, hs)) { done[i] = 1; cnt++; D.push_back(vals[i]); hs.add(vals[i]); order.push_back(vals[i]); prog = true; break; }
            }
            if (!prog) return false;
        }
        return true;
    }
    int peak_of(const Built& B) const {
        int ns = S.size(), n = B.vals.size();
        vector<int> last(n, -1);
        for (int k = ns; k < n; k++) { last[B.a[k]] = max(last[B.a[k]], k); last[B.b[k]] = max(last[B.b[k]], k); }
        vector<int> diff(n + 2, 0);
        for (int j = 0; j < n; j++) if (last[j] > j) { int from = max(j + 1, ns); if (from <= last[j] - 1) { diff[from]++; diff[last[j]]--; } }
        int peak = 0, cur = 0;
        for (int k = 0; k < n; k++) { cur += diff[k]; if (k >= ns) peak = max(peak, cur + 1); }
        return peak;
    }
    struct Der { char op; ll p, q; };
    bool build(const vector<ll>& order, Built& B, int& peak, const unordered_map<ll, Der>* pref = nullptr) const {
        int ns = S.size();
        B.vals.assign(S.begin(), S.end()); B.op.assign(ns, 0); B.a.assign(ns, -1); B.b.assign(ns, -1);
        unordered_map<ll, int> pos; for (int i = 0; i < ns; i++) pos.emplace(S[i], i);
        vector<ll> D(S.begin(), S.end()); HSet hs(1024); for (ll s : S) hs.add(s);
        for (ll x : order) {
            char op; ll p, q;
            bool got = false;
            if (pref) { auto it = pref->find(x); if (it != pref->end() && hs.has(it->second.p) && hs.has(it->second.q)) { op = it->second.op; p = it->second.p; q = it->second.q; got = true; } }
            if (!got && !derive(x, D, hs, op, p, q)) return false;
            B.vals.push_back(x); B.op.push_back(op); B.a.push_back(pos[p]); B.b.push_back(pos[q]);
            pos.emplace(x, (int)B.vals.size() - 1); D.push_back(x); hs.add(x);
        }
        peak = peak_of(B);
        return true;
    }
    // Re-schedule the DAG of B (derivations fixed) so that peak <= REGS. Forward list scheduler:
    // follow the old position while there is slack, otherwise take the ready node with the best net change.
    bool sched_fwd(const Built& B, Built& out, double jitter, int slack) {
        int ns = S.size(), n = B.vals.size(), m = n - ns;
        vector<int> uses(n, 0); vector<vector<int>> users(n);
        for (int k = ns; k < n; k++) { uses[B.a[k]]++; users[B.a[k]].push_back(k); if (B.b[k] != B.a[k]) { uses[B.b[k]]++; users[B.b[k]].push_back(k); } }
        vector<int> rem(uses); vector<char> done(n, 0); vector<int> wait(n, 0);
        for (int i = 0; i < ns; i++) done[i] = 1;
        int live = 0; for (int i = 0; i < ns; i++) if (uses[i] > 0) live++;
        vector<double> pr(n); uniform_real_distribution<double> U(0, 1);
        for (int k = ns; k < n; k++) pr[k] = k + jitter * U(rng) * m;
        vector<int> ready;
        for (int k = ns; k < n; k++) { wait[k] = (B.a[k] >= ns) + (B.b[k] >= ns && B.b[k] != B.a[k]); if (!wait[k]) ready.push_back(k); }
        vector<int> ord; ord.reserve(m);
        while ((int)ord.size() < m) {
            int best = -1; double bkey = 1e18; int bnet = 99, bpk = 0;
            for (int u : ready) {
                int killed = 0;
                if (rem[B.a[u]] == 1) killed++;
                if (B.b[u] != B.a[u] && rem[B.b[u]] == 1) killed++;
                if (B.b[u] == B.a[u] && rem[B.a[u]] == 1) {}  // counted once
                int pk = live - killed + 1;
                if (pk > REGS) continue;
                int net = (uses[u] > 0 ? 1 : 0) - killed;
                double key;
                if (live + 1 + slack <= REGS) key = pr[u];
                else key = net * 1e6 + pr[u];
                if (key < bkey) { bkey = key; best = u; bnet = net; bpk = pk; }
            }
            if (best < 0) return false;
            (void)bnet; (void)bpk;
            int u = best;
            ready.erase(find(ready.begin(), ready.end(), u));
            if (--rem[B.a[u]] == 0) live--;
            if (B.b[u] != B.a[u]) { if (--rem[B.b[u]] == 0) live--; }
            else if (rem[B.a[u]] > 0 && false) {}
            if (uses[u] > 0) live++;
            done[u] = 1; ord.push_back(u);
            for (int c : users[u]) if (--wait[c] == 0) ready.push_back(c);
        }
        // rebuild in new order
        vector<int> np(n); for (int i = 0; i < ns; i++) np[i] = i;
        out.vals.assign(S.begin(), S.end()); out.op.assign(ns, 0); out.a.assign(ns, -1); out.b.assign(ns, -1);
        for (int u : ord) { np[u] = out.vals.size(); out.vals.push_back(B.vals[u]); out.op.push_back(B.op[u]); out.a.push_back(np[B.a[u]]); out.b.push_back(np[B.b[u]]); }
        return peak_of(out) <= REGS;
    }
    // Reverse list scheduler: build the order from the end; a node can be placed (latest remaining) once all its
    // users are placed. Live set seen backwards: values whose some user is placed but which are not yet placed.
    bool sched_rev(const Built& B, Built& out, double jitter) {
        int ns = S.size(), n = B.vals.size(), m = n - ns;
        vector<vector<int>> users(n);
        for (int k = ns; k < n; k++) { users[B.a[k]].push_back(k); if (B.b[k] != B.a[k]) users[B.b[k]].push_back(k); }
        vector<int> wait(n, 0); for (int k = ns; k < n; k++) wait[k] = users[k].size();
        vector<char> placed(n, 0), opened(n, 0);
        vector<double> pr(n); uniform_real_distribution<double> U(0, 1);
        for (int k = ns; k < n; k++) pr[k] = -(k + jitter * U(rng) * m);
        vector<int> ready; for (int k = ns; k < n; k++) if (!wait[k]) ready.push_back(k);
        vector<int> rord; rord.reserve(m);
        // opened = has a placed user; live (backwards) = opened & (start or not placed)
        int live = 0;
        while ((int)rord.size() < m) {
            int best = -1; double bkey = 1e18;
            for (int u : ready) {
                // placing u (at the earliest-so-far position): u stops being live after this (it is defined here);
                // its operands become live if not opened yet. Peak at u's step = live_after_operands_opened - [u live] + 1
                int add = 0;
                int a = B.a[u], b = B.b[u];
                if (!opened[a]) add++;
                if (b != a && !opened[b]) add++;
                int liveAt = live - (opened[u] ? 1 : 0) + add; // values alive across the step (operands with later use counted below)
                // operands whose last use is exactly u do not count during u's step: an operand is "last used" at u
                // iff it was not opened before (no later user placed). Those are the 'add' ones.
                int pk = liveAt - add + 1;
                if (pk > REGS) continue;
                int net = add - (opened[u] ? 1 : 0);
                double key = net * 1e6 + pr[u];
                if (live + 2 < REGS) key = pr[u];
                if (key < bkey) { bkey = key; best = u; }
            }
            if (best < 0) return false;
            int u = best;
            ready.erase(find(ready.begin(), ready.end(), u));
            if (opened[u]) live--;
            placed[u] = 1; rord.push_back(u);
            int a = B.a[u], b = B.b[u];
            for (int x : {a, b}) {
                if (!opened[x]) { opened[x] = 1; live++; }
                if (x >= ns && x == a) { if (--wait[x] == 0) ready.push_back(x); }
                else if (x >= ns && x == b && b != a) { if (--wait[x] == 0) ready.push_back(x); }
                if (b == a) break;
            }
        }
        reverse(rord.begin(), rord.end());
        vector<int> np(n); for (int i = 0; i < ns; i++) np[i] = i;
        out.vals.assign(S.begin(), S.end()); out.op.assign(ns, 0); out.a.assign(ns, -1); out.b.assign(ns, -1);
        for (int u : rord) { np[u] = out.vals.size(); out.vals.push_back(B.vals[u]); out.op.push_back(B.op[u]); out.a.push_back(np[B.a[u]]); out.b.push_back(np[B.b[u]]); }
        return peak_of(out) <= REGS;
    }
    bool refit(const Built& B, Built& out) {
        for (int t = 0; t < REFIT; t++) {
            double j = (t == 0) ? 0.0 : 0.02 * (1 << min(t, 5));
            bool ok = (t & 1) ? sched_rev(B, out, j) : sched_fwd(B, out, j, (int)(rng() % 3));
            if (ok) return true;
        }
        return false;
    }

    static void branches(ll u, const vector<ll>& D, ll LIM, vector<ll>& out) {
        out.clear();
        for (ll d : D) {
            if (u > d) out.push_back(u - d);
            if (d > u) out.push_back(d - u);
            if ((LL)u + d <= LIM) out.push_back(u + d);
            if (u % d == 0) out.push_back(u / d);
            if (d % u == 0) out.push_back(d / u);
            if ((LL)u * d <= LIM) out.push_back(u * d);
        }
        if (u % 2 == 0) out.push_back(u / 2);
        ll r = (ll)sqrtl((long double)u); while (r * r > u) r--; while ((r + 1) * (r + 1) <= u) r++;
        if (r * r == u) out.push_back(r);
    }
    void buildP1(const vector<ll>& D) {
        P1.rollback(0);
        int n = D.size();
        for (int i = 0; i < n; i++) for (int j = i; j < n; j++) {
            ll a = D[i], b = D[j]; if (a < b) swap(a, b);
            if ((LL)a + b <= LIM) P1.add(a + b);
            if ((LL)a * b <= LIM) P1.add(a * b);
            if (a > b) P1.add(a - b);
            if (a % b == 0) P1.add(a / b);
            if (P1.log.size() > (size_t)(P1.mask / 2)) return;
        }
    }
    bool make(ll u, int b, vector<ll>& D, HSet& hs, vector<ll>& W) {
        if (derivable(u, D, hs)) return true;
        if (b <= 0) return false;
        buildP1(D);
        vector<ll> br; branches(u, D, LIM, br);
        shuffle(br.begin(), br.end(), rng);
        for (ll x : br) if (x > 0 && !hs.has(x) && P1.has(x)) { W.push_back(x); D.push_back(x); hs.add(x); return true; }
        if (b < 2) return false;
        vector<ll> br2;
        for (ll x : br) {
            if (x <= 0 || hs.has(x) || x > LIM) continue;
            branches(x, D, LIM, br2);
            for (ll y : br2) if (y > 0 && y != x && !hs.has(y) && P1.has(y)) {
                W.push_back(y); W.push_back(x); D.push_back(y); hs.add(y); D.push_back(x); hs.add(x); return true;
            }
        }
        // MITM over P1, random start offset for diversity
        size_t nl = P1.log.size(); if (!nl) return false;
        size_t off = rng() % nl;
        for (size_t z = 0; z < nl; z++) {
            ll x = P1.t[P1.log[(z + off) % nl]]; if (hs.has(x)) continue;
            ll c[4]; int nc = 0;
            if (u > x) c[nc++] = u - x;
            if (x > u) c[nc++] = x - u;
            if (u % x == 0) c[nc++] = u / x;
            if ((LL)u * x <= LIM) c[nc++] = u * x;
            for (int k = 0; k < nc; k++) { ll y = c[k]; if (y > 0 && !hs.has(y) && P1.has(y)) {
                W.push_back(x); D.push_back(x); hs.add(x);
                if (y != x) { W.push_back(y); D.push_back(y); hs.add(y); }
                return true; } }
        }
        return false;
    }
    void closure(vector<ll>& D, HSet& hs, vector<ll>& U) const {
        bool ch = true;
        while (ch && !U.empty()) {
            ch = false;
            for (size_t i = 0; i < U.size();) {
                if (derivable(U[i], D, hs)) { D.push_back(U[i]); hs.add(U[i]); U.erase(U.begin() + i); ch = true; }
                else i++;
            }
        }
    }

    // returns best value list (program order, fits REGS)
    void run(double secs, Built& bestB) {
        tset = HSet(); for (ll t : T) tset.add(t);
        int ns = S.size();
        auto t0 = chrono::steady_clock::now();
        Built B; int peak;
        {   // initial state from the original derivations (keeps the original register pressure)
            B.vals.assign(S.begin(), S.end()); B.op.assign(ns, 0); B.a.assign(ns, -1); B.b.assign(ns, -1);
            unordered_map<ll, int> pos; for (int i = 0; i < ns; i++) pos.emplace(S[i], i);
            bool okb = true;
            for (size_t i = 0; i < D0.size(); i++) {
                auto ia = pos.find(D0[i][0]), ib = pos.find(D0[i][1]);
                if (ia == pos.end() || ib == pos.end()) { okb = false; break; }
                B.vals.push_back(D0[i][2]); B.op.push_back(O0[i]); B.a.push_back(ia->second); B.b.push_back(ib->second);
                pos.emplace(D0[i][2], (int)B.vals.size() - 1);
            }
            if (!okb && !build(V, B, peak)) { bestB.vals.clear(); return; }
            peak = peak_of(B);
        }
        if (peak > REGS) { Built B2; if (refit(B, B2)) B = B2; else { bestB.vals.clear(); return; } }
        bestB = B; size_t bestLen = V.size(); long sinceBest = 0;
        while (true) {
            if ((st_it & 7) == 0 && chrono::duration<double>(chrono::steady_clock::now() - t0).count() > secs) break;
            st_it++; sinceBest++;
            if ((long)V.size() > (long)bestLen && sinceBest > RESET) {
                B = bestB; V.assign(B.vals.begin() + ns, B.vals.end()); sinceBest = 0; st_reset++;
            }
            int n = B.vals.size(); if (n <= ns) break;
            vector<vector<int>> cons(n);
            for (int k = ns; k < n; k++) { cons[B.a[k]].push_back(k); if (B.b[k] != B.a[k]) cons[B.b[k]].push_back(k); }
            vector<char> inR(n, 0); vector<int> R;
            int nroots = (rng() % 10 < 3) ? 2 : 1;
            for (int q = 0; q < nroots; q++) {
                int r;
                if (q == 1 && rng() % 2 && !cons[R[0]].empty()) r = cons[R[0]][rng() % cons[R[0]].size()];  // a consumer of the first root
                else r = ns + rng() % (n - ns);
                if (!inR[r]) { inR[r] = 1; R.push_back(r); }
            }
            bool ch = true; int cap = 3 + rng() % 8;
            while (ch && (int)R.size() < cap) {
                ch = false;
                for (size_t z = 0; z < R.size() && (int)R.size() < cap; z++) {
                    int x = R[z];
                    for (int p : {B.a[x], B.b[x]}) {
                        if (p < ns || inR[p]) continue;
                        bool priv = true; for (int c : cons[p]) if (!inR[c]) { priv = false; break; }
                        if (priv) { inR[p] = 1; R.push_back(p); ch = true; }
                    }
                }
            }
            int tR = 0; for (int x : R) if (tset.has(B.vals[x])) tR++;
            int nonT = R.size() - tR;
            double rr = (double)(rng() % 1000000) / 1e6;
            int extra = rr < 0.5 ? 0 : (rr < 1.0 - PW ? 1 : 2);
            if (extra == 2 && (long)V.size() + 1 > (long)bestLen + DEV) extra = 1;
            int budget = nonT - 1 + extra;
            if (budget < 0) continue;
            vector<ll> D(S.begin(), S.end()); HSet hs(1024); for (ll s : S) hs.add(s);
            vector<ll> U;
            for (int k = ns; k < n; k++) if (!inR[k]) U.push_back(B.vals[k]);
            for (int x : R) if (tset.has(B.vals[x])) U.push_back(B.vals[x]);
            closure(D, hs, U);
            vector<ll> W; bool ok = true;
            while (!U.empty()) {
                ll u = U.front();
                int nb = min(2, budget - (int)W.size());
                if (nb < 0 || !make(u, nb, D, hs, W)) { ok = false; break; }
                closure(D, hs, U);
            }
            if (!ok || (int)W.size() > budget) continue;
            vector<ll> vals; vector<double> prio;
            int rmin = *min_element(R.begin(), R.end());
            for (int k = ns; k < n; k++) if (!inR[k] || tset.has(B.vals[k])) { vals.push_back(B.vals[k]); prio.push_back(k); }
            for (size_t j = 0; j < W.size(); j++) { vals.push_back(W[j]); prio.push_back(rmin - 0.5 + 0.001 * j); }
            { HSet sx(1024); for (ll s : S) sx.add(s); vector<ll> v2; vector<double> p2;
              for (size_t j = 0; j < vals.size(); j++) if (!sx.has(vals[j])) { sx.add(vals[j]); v2.push_back(vals[j]); p2.push_back(prio[j]); }
              vals.swap(v2); prio.swap(p2); }
            if (vals.size() > V.size() + (extra == 2 ? 1 : 0)) continue;
            vector<ll> order;
            if (!order_values(vals, prio, order)) continue;
            Built B2; int pk;
            bool usePref = (rng() % 4) != 0;
            unordered_map<ll, Der> pref;
            if (usePref) { pref.reserve(n * 2); for (int k = ns; k < n; k++) pref[B.vals[k]] = Der{B.op[k], B.vals[B.a[k]], B.vals[B.b[k]]}; }
            if (!build(order, B2, pk, usePref ? &pref : nullptr)) continue;
            if (pk > REGS) {
                st_peakrej++;
                Built B3; if (!refit(B2, B3)) continue;
                st_refit++; B2 = B3; order.assign(B2.vals.begin() + ns, B2.vals.end());
            }
            if (order.size() > V.size() + (extra == 2 ? 1 : 0)) continue;
            if (order.size() > V.size()) st_worse++;
            else if (order.size() == V.size()) st_side++;
            V = order; B = B2;
            if (V.size() < bestLen) {
                st_gain += bestLen - V.size();
                if (VERB) fprintf(stderr, "%s: %zu -> %zu\n", id.c_str(), bestLen, V.size());
                bestLen = V.size(); bestB = B; sinceBest = 0;
            }
        }
    }
};

struct Job { string id; ll L; vector<ll> S, T; vector<ll> V; size_t orig; vector<array<ll,3>> D0; vector<char> O0; };

int main(int argc, char** argv) {
    double secs = argc > 1 ? atof(argv[1]) : 5;
    unsigned long long seed = argc > 2 ? atoll(argv[2]) : 1;
    int th = argc > 3 ? atoi(argv[3]) : 1;
    vector<Job> jobs;
    string id;
    while (cin >> id) {
        Job j; j.id = id; int ns, nt, n; cin >> j.L >> ns >> nt >> n;
        j.S.resize(ns); for (auto& x : j.S) cin >> x;
        j.T.resize(nt); for (auto& x : j.T) cin >> x;
        unordered_set<ll> seen(j.S.begin(), j.S.end());
        for (int i = 0; i < n; i++) { string op; ll a, b, c; cin >> op >> a >> b >> c; if (!seen.count(c)) { seen.insert(c); j.V.push_back(c); j.D0.push_back({a, b, c}); j.O0.push_back(op[0]); } }
        j.orig = n; jobs.push_back(j);
    }
    // dedupe starts
    for (auto& j : jobs) { vector<ll> s; unordered_set<ll> q; for (ll x : j.S) if (q.insert(x).second) s.push_back(x); j.S = s; }
    atomic<int> next{0}; mutex mo; long totgain = 0, totside = 0, totrej = 0, totrefit = 0;
    vector<thread> ts;
    for (int t = 0; t < th; t++) ts.emplace_back([&, t]() {
        while (true) {
            int k = next++; if (k >= (int)jobs.size()) break;
            Job& j = jobs[k];
            Solver s; s.id = j.id; s.LIM = j.L; s.S = j.S; s.T = j.T; s.V = j.V; s.D0 = j.D0; s.O0 = j.O0; s.rng.seed(seed * 1000003ULL + k);
            Built best; s.run(secs, best);
            lock_guard<mutex> g(mo);
            totgain += s.st_gain; totside += s.st_side; totrej += s.st_peakrej; totrefit += s.st_refit;
            if (VERB) fprintf(stderr, "%s it=%ld side=%ld worse=%ld reset=%ld peakrej=%ld refit=%ld gain=%ld\n", j.id.c_str(), s.st_it, s.st_side, s.st_worse, s.st_reset, s.st_peakrej, s.st_refit, s.st_gain);
            int ns = s.S.size();
            if (!best.vals.empty() && best.vals.size() - ns < j.orig) {
                printf("%s %zu\n", j.id.c_str(), best.vals.size() - ns);
                for (size_t q = ns; q < best.vals.size(); q++) printf("%c %lld %lld %lld\n", best.op[q], best.vals[best.a[q]], best.vals[best.b[q]], best.vals[q]);
                fflush(stdout);
            }
        }
    });
    for (auto& x : ts) x.join();
    fprintf(stderr, "total gain %ld side %ld peakrej %ld refit %ld\n", totgain, totside, totrej, totrefit);
}
