"""Next-gameweek-only £101m Day 1 board, driven by master xPts."""
from collections import Counter
from math import fsum, isfinite

CAP_TENTHS = 1010
QUOTAS = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
XI_MIN = {"GK": 1, "DEF": 3, "MID": 2, "FWD": 1}
XI_MAX = {"GK": 1, "DEF": 5, "MID": 5, "FWD": 3}


def select_day1_value_board(roster, weekly, *, gameweek):
    """Maximize XI + captain xPts. Transfers-in break xPts ties, not override them."""
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import lil_matrix

    by_id = {p["player_id"]: p for p in roster}
    if len(by_id) != len(roster):
        raise ValueError("Duplicate forecast roster player")
    scores = {}
    for w in weekly:
        if w["gameweek"] != gameweek:
            continue
        pid = w["player_id"]
        if pid in scores or pid not in by_id:
            raise ValueError("Invalid weekly forecast identity")
        scores[pid] = w
    if set(scores) != set(by_id):
        raise ValueError("Incomplete next-week forecast")
    players = []
    for pid, p in sorted(by_id.items()):
        w = scores[pid]
        if w["coverage"] == "pending":
            continue
        xp, mins = w["gameweek_expected_points"], w["expected_minutes"]
        buys = p["transfers_in_event"]
        if (p["position"] not in QUOTAS or not isfinite(xp) or not isfinite(mins) or mins < 0
                or type(buys) is not int or buys < 0):
            raise ValueError("Invalid xPts, minutes or transfers-in input")
        if p["status"] != "a" and p["position"] != "GK":
            continue
        players.append((pid, p["position"],p["team_id"],round(10*p["price"]),xp,mins,buys,p["status"]))
    keepers = [i for i,p in enumerate(players) if p[1]=="GK" and p[5]>0 and p[7]=="a"]
    reserves = [i for i,p in enumerate(players) if p[1]=="GK" and p[5]==0]
    if not keepers or not reserves:
        raise ValueError("No eligible starting keeper or zero-minute reserve")
    k = min(keepers,key=lambda i:(-players[i][4],-players[i][6],players[i][3],players[i][0]))
    cheapest = min(players[i][3] for i in reserves)
    reserve_set = {i for i in reserves if players[i][3]==cheapest}
    n = len(players)
    limits = []
    add = lambda coefficients, low, high: limits.append((coefficients,low,high))
    for pos, quota in QUOTAS.items():
        ids = [i for i,p in enumerate(players) if p[1] == pos]
        add({i:1 for i in ids},quota,quota)
        add({n+i:1 for i in ids},XI_MIN[pos],XI_MAX[pos])
    for club in {p[2] for p in players}:
        add({i:1 for i,p in enumerate(players) if p[2] == club},0,3)
    add({i:p[3] for i,p in enumerate(players)},0,CAP_TENTHS)
    add({n+i:1 for i in range(n)},11,11)
    add({2*n+i:1 for i in range(n)},1,1)
    add({n+k:1},1,1)
    add({i:1 for i in reserve_set},1,1)
    for i in range(n):
        add({n+i:1,i:-1},-1,0)
        add({2*n+i:1,n+i:-1},-1,0)
    xp = np.array([0]*n+[p[4] for p in players]*2)
    # Only the XI's transfer-in counts break forecast ties. Secondary total
    # price favors budget flexibility where both objectives are tied.
    buzz = np.array([0]*n+[p[6] for p in players]+[0]*n)
    price = np.array([p[3] for p in players]+[0]*(2*n))

    def solve(goal):
        mat=lil_matrix((len(limits),3*n))
        lo,hi=[],[]
        for row,(co,a,b) in enumerate(limits):
            for col,value in co.items():
                mat[row,col]=value
            lo.append(a); hi.append(b)
        result=milp(-goal,integrality=np.ones(3*n),bounds=Bounds(0,1),
                    constraints=LinearConstraint(mat.tocsr(),lo,hi),
                    options={"time_limit":30,"mip_rel_gap":0})
        if not result.success:
            raise ValueError("No verified optimum for the £101m Value Board")
        return np.rint(result.x).astype(int)

    candidate = solve(xp)
    add({i:float(v) for i,v in enumerate(xp) if v},float(xp@candidate)-1e-6,np.inf)
    popular = solve(buzz)
    add({i:float(v) for i,v in enumerate(buzz) if v},int(buzz@popular),np.inf)
    chosen = solve(-price)
    ids=[i for i in range(n) if chosen[i]]
    xi=[i for i in ids if chosen[n+i]]
    order=lambda i:(-players[i][4],-players[i][6],players[i][0])
    ranked=sorted(xi,key=order)
    captain=next(i for i in xi if chosen[2*n+i])
    vice=next(i for i in ranked if i!=captain)
    bench=sorted(set(ids)-set(xi),key=lambda i:(players[i][1]!="GK",*order(i)))
    reserve=bench[0]
    cost=int(price@chosen)
    if not (len(ids)==15 and len(xi)==11 and k in xi and reserve in reserve_set and
            Counter(players[i][1] for i in ids)==QUOTAS and
            max(Counter(players[i][2] for i in ids).values())<=3 and cost<=CAP_TENTHS):
        raise ValueError("Value Board failed squad postconditions")
    pid=lambda i:players[i][0]
    return dict(status="ready", personalized=False, budget_tenths=CAP_TENTHS, cost_tenths=cost,
                gameweek=gameweek, squad_ids=[pid(i) for i in ids], xi=[pid(i) for i in xi],
                bench=[pid(i) for i in bench], captain_id=pid(captain), vice_captain_id=pid(vice),
                starting_keeper_id=pid(k), reserve_keeper_id=pid(reserve),
                xi_plus_captain_xpts=fsum([*(players[i][4] for i in xi),players[captain][4]]),
                transfers_in_event={str(pid(i)):players[i][6] for i in ids},
                selection="next_gameweek_xpts_then_transfers_in")
