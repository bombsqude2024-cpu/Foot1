# ba_meta require api 9
# StudioBon-FOOT1  |  Studio Soccer: map + game mode for BombSquad
#
# Contains:
#   * Map  "Studio Soccer Pitch"  (striped green pitch, white markings, floodlights)
#   * Game "Studio Soccer"        (ball, goals, 3D scoreboard EST vs PRS,
#                                  referee bot, TV-style goal / result graphics)
#   * Plugin that registers the map (installer enables it automatically)
#
# Tweak the constants below if something looks off on your device.

from __future__ import annotations

import math
import random

import babase
import bascenev1 as bs
from bascenev1lib.actor.playerspaz import PlayerSpaz
from bascenev1lib.gameutils import SharedObjects
from bascenev1lib.maps import HockeyStadium

# --------------------------------------------------------------------------
# Settings you can tweak
# --------------------------------------------------------------------------
MAP_NAME = 'Studio Soccer Pitch'
TEAM_TAGS = ('EST', 'PRS')                       # team 0 (blue) / team 1 (red)
TEAM_COLORS = ((0.30, 0.60, 1.00), (1.00, 0.32, 0.32))
REF_TITLE = 'REFEREE'                            # text above the referee head
REF_CHARACTER = 'Agent Johnson'
REF_ANGLE_OFFSET = 0.0                           # set 180 if he faces away from the ball
PITCH_Y = 0.03                                   # height of the grass overlay
PITCH_HALF_LENGTH = None                         # None = auto from goals
PITCH_HALF_WIDTH = None                          # None = auto
GREEN_A = (0.07, 0.40, 0.10)
GREEN_B = (0.10, 0.50, 0.13)
LINE_COLOR = (0.95, 0.95, 0.95)
DECORATE_PITCH = True
BALL_MESH = 'shield'
BALL_MESH_SCALE = 0.45
BALL_BODY_SCALE = 0.9
KICK_POWER = 1.7                                 # punch strength on the ball
RESULT_AFTER_GOAL_CHANCE = 0.5                   # chance of a result card after a goal


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def _err() -> None:
    try:
        babase.print_exception()
    except Exception:
        pass


def _snd(name: str, vol: float = 1.0) -> None:
    try:
        bs.getsound(name).play(volume=vol)
    except Exception:
        pass


def _tex(name: str):
    try:
        return bs.gettexture(name)
    except Exception:
        return None


def _kill(node) -> None:
    try:
        if node:
            node.delete()
    except Exception:
        pass


def _text(txt, pos, scale=1.0, color=(1, 1, 1), h='center', v='center',
          hatt='center', vatt='center', flat=0.0, shadow=0.5, maxw=0.0):
    attrs = {
        'text': txt, 'position': pos, 'scale': scale, 'color': color,
        'h_align': h, 'v_align': v, 'h_attach': hatt, 'v_attach': vatt,
        'flatness': flat, 'shadow': shadow,
    }
    if maxw:
        attrs['maxwidth'] = maxw
    return bs.newnode('text', attrs=attrs)


def _plate(pos, size, opacity=0.8, attach='center'):
    return bs.newnode('image', attrs={
        'texture': _tex('shadow'), 'attach': attach, 'position': pos,
        'scale': size, 'opacity': opacity})


class Text3D:
    """Text with an extruded (3D) look made from stacked layers."""

    def __init__(self, text, pos, scale, color, depth=4, h='center',
                 hatt='center', vatt='center', step=1.3, maxw=0.0,
                 back=(0.02, 0.03, 0.08)):
        self.base = scale
        self.layers = []
        self.pairs = []
        for i in range(depth, 0, -1):
            p = (pos[0] + i * step, pos[1] - i * step)
            n = _text(text, p, scale, back, h, 'center', hatt, vatt,
                      flat=1.0, shadow=0.0, maxw=maxw)
            self.layers.append(n)
            self.pairs.append((n, p))
        n = _text(text, pos, scale, color, h, 'center', hatt, vatt,
                  flat=0.35, shadow=0.0, maxw=maxw)
        self.layers.append(n)
        self.pairs.append((n, pos))

    def set(self, text) -> None:
        for n in self.layers:
            try:
                n.text = text
            except Exception:
                pass

    def pop(self) -> None:
        for n in self.layers:
            try:
                bs.animate(n, 'scale', {0: self.base * 1.7, 0.35: self.base})
            except Exception:
                pass


def _present(items, hold=4.5, dx=-1500.0, intro=0.45, outro=0.4) -> None:
    """Slide nodes in from the side, hold, then slide out and delete."""
    t_hold = intro + hold
    for node, (x, y) in items:
        try:
            bs.animate_array(node, 'position', 2, {
                0.0: (x + dx, y), intro * 0.7: (x + 28, y), intro: (x, y),
                t_hold: (x, y), t_hold + outro: (x - dx, y)})
            bs.timer(t_hold + outro + 0.05, bs.Call(_kill, node))
        except Exception:
            _err()


def _clock_str(sec) -> str:
    sec = max(0, int(sec))
    return '%02d:%02d' % (sec // 60, sec % 60)


# --------------------------------------------------------------------------
# Map
# --------------------------------------------------------------------------
def _quad(cx, cz, w, d, color, opacity=1.0, y=PITCH_Y):
    n = bs.newnode('locator', attrs={
        'shape': 'box', 'position': (cx, y, cz), 'color': color,
        'opacity': opacity, 'draw_beauty': True, 'additive': False})
    for size in ((w, 0.0, d), (w, d), (w,)):
        try:
            n.size = size
            break
        except Exception:
            continue
    return n


def _ring(cx, cz, diameter, color, y=PITCH_Y + 0.01):
    n = bs.newnode('locator', attrs={
        'shape': 'circleOutline', 'position': (cx, y, cz), 'color': color,
        'opacity': 1.0, 'draw_beauty': True, 'additive': False})
    try:
        n.size = (diameter,)
    except Exception:
        pass
    return n


class StudioPitch(HockeyStadium):
    """Hockey-rink geometry (goals/nets/boards) dressed up as a soccer pitch."""

    name = MAP_NAME

    @classmethod
    def get_play_types(cls):
        return ['football', 'hockey', 'melee', 'keep_away', 'team_flag']

    def __init__(self, vr_overlay_offset=None):
        super().__init__(vr_overlay_offset=vr_overlay_offset)
        half_l, half_w = 8.0, 4.6
        try:
            b1 = self.defs.boxes['goal1']
            b2 = self.defs.boxes['goal2']
            half_l = abs(b1[0] - b2[0]) / 2.0
            half_w = half_l * 0.58
        except Exception:
            pass
        if PITCH_HALF_LENGTH:
            half_l = PITCH_HALF_LENGTH
        if PITCH_HALF_WIDTH:
            half_w = PITCH_HALF_WIDTH
        self.pitch_half_l = half_l
        self.pitch_half_w = half_w
        try:
            gn = bs.getactivity().globalsnode
            gn.tint = (0.62, 0.68, 0.80)
            gn.ambient_color = (0.78, 0.85, 0.92)
            gn.vignette_outer = (0.35, 0.40, 0.45)
            gn.vignette_inner = (0.78, 0.80, 0.85)
        except Exception:
            _err()
        if DECORATE_PITCH:
            try:
                self._build_pitch()
            except Exception:
                _err()
        try:
            self._build_lights()
        except Exception:
            _err()

    def _build_pitch(self) -> None:
        L, W = self.pitch_half_l, self.pitch_half_w
        n = 12
        sw = 2.0 * L / n
        for i in range(n):
            col = GREEN_A if i % 2 == 0 else GREEN_B
            _quad(-L + sw * (i + 0.5), 0.0, sw + 0.02, 2 * W, col)
        t = 0.14
        _quad(0, W, 2 * L, t, LINE_COLOR)
        _quad(0, -W, 2 * L, t, LINE_COLOR)
        _quad(L, 0, t, 2 * W, LINE_COLOR)
        _quad(-L, 0, t, 2 * W, LINE_COLOR)
        _quad(0, 0, t, 2 * W, LINE_COLOR)
        _ring(0, 0, W * 0.95, LINE_COLOR)
        _ring(0, 0, 0.35, LINE_COLOR)
        for s in (-1, 1):
            # penalty area
            depth, pw = L * 0.30, W * 0.58
            _quad(s * (L - depth), 0, t, 2 * pw, LINE_COLOR)
            _quad(s * (L - depth / 2), pw, depth, t, LINE_COLOR)
            _quad(s * (L - depth / 2), -pw, depth, t, LINE_COLOR)
            # goal area
            depth2, gw = L * 0.12, W * 0.30
            _quad(s * (L - depth2), 0, t, 2 * gw, LINE_COLOR)
            _quad(s * (L - depth2 / 2), gw, depth2, t, LINE_COLOR)
            _quad(s * (L - depth2 / 2), -gw, depth2, t, LINE_COLOR)
            _ring(s * (L - depth * 0.78), 0, 0.3, LINE_COLOR)

    def _build_lights(self) -> None:
        L, W = self.pitch_half_l, self.pitch_half_w
        for sx in (-1, 1):
            for sz in (-1, 1):
                bs.newnode('light', attrs={
                    'position': (sx * L * 0.75, 9.0, sz * W * 1.6),
                    'color': (1.0, 0.97, 0.88), 'radius': 0.9,
                    'intensity': 1.1, 'volume_intensity_scale': 0.8,
                    'height_attenuated': False})


# --------------------------------------------------------------------------
# Ball
# --------------------------------------------------------------------------
class BallDiedMessage:
    def __init__(self, ball) -> None:
        self.ball = ball


class Player(bs.Player['Team']):
    pass


class Team(bs.Team[Player]):
    def __init__(self) -> None:
        self.score = 0


class Ball(bs.Actor):
    def __init__(self, game, position=(0.0, 1.2, 0.0)) -> None:
        super().__init__()
        shared = SharedObjects.get()
        self.last_players_to_touch: dict = {}
        self.last_player = None
        self.scored = False
        self.node = bs.newnode('prop', delegate=self, attrs={
            'mesh': bs.getmesh(BALL_MESH),
            'color_texture': _tex('white'),
            'body': 'sphere',
            'body_scale': BALL_BODY_SCALE,
            'mesh_scale': BALL_MESH_SCALE,
            'density': 5.0,
            'damping': 0.35,
            'gravity_scale': 1.0,
            'shadow_size': 0.8,
            'reflection': 'soft',
            'reflection_scale': [0.3],
            'position': position,
            'materials': [shared.object_material, game.ball_material]})
        self._light = bs.newnode('light', owner=self.node, attrs={
            'color': (1.0, 1.0, 1.0), 'radius': 0.14, 'intensity': 0.5,
            'volume_intensity_scale': 0.0})
        self.node.connectattr('position', self._light, 'position')
        self._trail_timer = bs.Timer(0.06, bs.WeakCall(self._trail), repeat=True)

    def _trail(self) -> None:
        if not self.node:
            return
        try:
            v = self.node.velocity
            speed = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
            if speed > 7.0:
                bs.emitfx(position=self.node.position, velocity=(0, 0.5, 0),
                          count=3, scale=0.5, spread=0.1, chunk_type='spark')
        except Exception:
            pass

    def handlemessage(self, msg):
        if isinstance(msg, bs.DieMessage):
            if self.node:
                self.node.delete()
            activity = self.getactivity(doraise=False)
            if activity and not msg.immediate:
                activity.handlemessage(BallDiedMessage(self))
        elif isinstance(msg, bs.OutOfBoundsMessage):
            self.handlemessage(bs.DieMessage())
        elif isinstance(msg, bs.HitMessage):
            if not self.node:
                return None
            fd = msg.force_direction
            if fd is None:
                fd = (0.0, 0.0, 0.0)
            self.node.handlemessage(
                'impulse', msg.pos[0], msg.pos[1], msg.pos[2],
                msg.velocity[0], msg.velocity[1], msg.velocity[2],
                KICK_POWER * msg.magnitude, KICK_POWER * msg.velocity_magnitude,
                msg.radius, 0, fd[0], fd[1], fd[2])
            s_player = msg.get_source_player(Player)
            if s_player is not None:
                activity = self.getactivity(doraise=False)
                if activity and s_player in activity.players:
                    self.last_players_to_touch[s_player.team.id] = s_player
                    self.last_player = s_player
        else:
            return super().handlemessage(msg)
        return None


# --------------------------------------------------------------------------
# Referee (agent standing outside the pitch, always watching the ball)
# --------------------------------------------------------------------------
class Referee:
    def __init__(self, pos, ball_pos_getter) -> None:
        self.pos = pos
        self._get = ball_pos_getter
        self.spaz = None
        self._timer = None
        try:
            from bascenev1lib.actor.spaz import Spaz
            self.spaz = Spaz(color=(0.08, 0.08, 0.10),
                             highlight=(0.9, 0.9, 0.9),
                             character=REF_CHARACTER,
                             source_player=None,
                             start_invincible=False,
                             can_accept_powerups=False)
            n = self.spaz.node
            n.invincible = True
            n.fly = True
            n.name = REF_TITLE
            n.name_color = (1.0, 0.85, 0.2)
            self.spaz.handlemessage(bs.StandMessage(pos, 0.0))
            self._timer = bs.Timer(0.05, bs.WeakCall(self.update), repeat=True)
        except Exception:
            _err()

    def update(self) -> None:
        try:
            if not self.spaz or not self.spaz.node:
                return
            bp = self._get()
            if bp is None:
                return
            dx = bp[0] - self.pos[0]
            dz = bp[2] - self.pos[2]
            ang = math.degrees(math.atan2(dx, dz)) + REF_ANGLE_OFFSET
            self.spaz.handlemessage(bs.StandMessage(self.pos, ang))
        except Exception:
            pass

    def cheer(self) -> None:
        try:
            if self.spaz and self.spaz.node:
                self.spaz.handlemessage(bs.CelebrateMessage(1.5))
        except Exception:
            pass


# --------------------------------------------------------------------------
# 3D scoreboard
# --------------------------------------------------------------------------
class Board:
    def __init__(self, score_to_win: int, timed: bool) -> None:
        self.nodes = []
        for _ in range(3):
            self.nodes.append(_plate((0, -52), (660, 128), 0.9, 'topCenter'))
        for _ in range(2):
            self.nodes.append(_plate((0, -120), (250, 62), 0.9, 'topCenter'))
        top = dict(hatt='center', vatt='top')
        self.tag_l = Text3D(TEAM_TAGS[0], (-222, -50), 1.75, TEAM_COLORS[0], **top)
        self.tag_r = Text3D(TEAM_TAGS[1], (222, -50), 1.75, TEAM_COLORS[1], **top)
        self.sa = Text3D('0', (-92, -52), 3.0, (1, 1, 1), **top)
        self.sb = Text3D('0', (92, -52), 3.0, (1, 1, 1), **top)
        self.colon = Text3D(':', (0, -50), 2.6, (1.0, 0.85, 0.2), depth=3, **top)
        self.clock = Text3D('00:00', (0, -121), 1.2, (1.0, 0.93, 0.55),
                            depth=2, **top)
        live = _text('LIVE', (-222, -121), 0.85, (1.0, 0.25, 0.25),
                     hatt='center', vatt='top')
        self.nodes.append(live)
        try:
            bs.animate(live, 'scale', {0: 0.85, 0.5: 1.0, 1.0: 0.85}, loop=True)
        except Exception:
            pass
        info = 'FIRST TO %d' % score_to_win
        self.nodes.append(_text(info, (222, -121), 0.75, (0.8, 0.85, 0.95),
                                hatt='center', vatt='top'))

    def set_scores(self, a: int, b: int, pop: int = -1) -> None:
        self.sa.set(str(a))
        self.sb.set(str(b))
        if pop == 0:
            self.sa.pop()
        elif pop == 1:
            self.sb.pop()

    def set_clock(self, sec) -> None:
        self.clock.set(_clock_str(sec))


# --------------------------------------------------------------------------
# TV style graphics
# --------------------------------------------------------------------------
class Broadcast:
    def kickoff(self) -> None:
        t = Text3D('KICK OFF', (0, 120), 3.4, (1.0, 0.85, 0.2), depth=5)
        for n in t.layers:
            bs.animate(n, 'scale', {0: 0.0, 0.25: t.base * 1.3, 0.4: t.base,
                                    1.6: t.base, 1.95: 0.0})
            bs.timer(2.1, bs.Call(_kill, n))

    def goal(self, name, icon, team_idx, own, sa, sb, clock) -> None:
        col = TEAM_COLORS[team_idx]
        tag = TEAM_TAGS[team_idx]
        # 1) giant GOAL text
        big = Text3D('OWN GOAL' if own else 'GOAL!', (0, 150),
                     4.2 if own else 5.4, (1.0, 0.85, 0.2), depth=6)
        for n in big.layers:
            bs.animate(n, 'scale', {0: 0.0, 0.22: big.base * 1.35,
                                    0.4: big.base, 2.0: big.base, 2.35: 0.0})
            bs.timer(2.5, bs.Call(_kill, n))
        # 2) lower-third banner
        y = -215
        items = []
        for _ in range(3):
            items.append((_plate((0, y), (1260, 240), 0.88), (0, y)))
        if icon:
            try:
                img = bs.newnode('image', attrs={
                    'texture': icon['texture'],
                    'tint_texture': icon['tint_texture'],
                    'tint_color': icon['tint_color'],
                    'tint2_color': icon['tint2_color'],
                    'attach': 'center', 'position': (-520, y),
                    'scale': (170, 170)})
                items.append((img, (-520, y)))
            except Exception:
                _err()
        nm = Text3D(name, (-410, y + 25), 2.3, (1, 1, 1), h='left', depth=3,
                    maxw=470)
        items += nm.pairs
        sub = Text3D(('OWN GOAL  -  ' if own else 'GOAL  -  ') + tag,
                     (-410, y - 38), 1.25, col, h='left', depth=2, maxw=470)
        items += sub.pairs
        l = Text3D(TEAM_TAGS[0], (225, y + 8), 1.9, TEAM_COLORS[0], depth=3)
        m = Text3D('%d - %d' % (sa, sb), (365, y + 8), 3.0, (1, 1, 1), depth=4)
        r = Text3D(TEAM_TAGS[1], (505, y + 8), 1.9, TEAM_COLORS[1], depth=3)
        items += l.pairs + m.pairs + r.pairs
        tm = _text(clock, (365, y - 52), 1.0, (1.0, 0.93, 0.55))
        items.append((tm, (365, y - 52)))
        _present(items, hold=4.6)

    def result(self, sa, sb, clock, title='CURRENT RESULT') -> None:
        y = 40
        items = []
        for _ in range(3):
            items.append((_plate((0, y), (1000, 300), 0.88), (0, y)))
        items += Text3D(title, (0, y + 95), 1.5, (1.0, 0.85, 0.2), depth=2).pairs
        items += Text3D(TEAM_TAGS[0], (-300, y + 5), 2.6, TEAM_COLORS[0]).pairs
        items += Text3D('%d : %d' % (sa, sb), (0, y + 5), 4.2, (1, 1, 1),
                        depth=5).pairs
        items += Text3D(TEAM_TAGS[1], (300, y + 5), 2.6, TEAM_COLORS[1]).pairs
        tm = _text('TIME  ' + clock, (0, y - 85), 1.2, (0.85, 0.9, 1.0))
        items.append((tm, (0, y - 85)))
        _present(items, hold=4.2)

    def final(self, sa, sb) -> None:
        y = 40
        items = []
        for _ in range(3):
            items.append((_plate((0, y), (1000, 330), 0.9), (0, y)))
        items += Text3D('FULL TIME', (0, y + 110), 2.2, (1.0, 0.85, 0.2),
                        depth=3).pairs
        items += Text3D(TEAM_TAGS[0], (-300, y + 10), 2.6, TEAM_COLORS[0]).pairs
        items += Text3D('%d : %d' % (sa, sb), (0, y + 10), 4.4, (1, 1, 1),
                        depth=5).pairs
        items += Text3D(TEAM_TAGS[1], (300, y + 10), 2.6, TEAM_COLORS[1]).pairs
        if sa == sb:
            verdict, vcol = 'DRAW', (0.9, 0.9, 0.9)
        else:
            w = 0 if sa > sb else 1
            verdict, vcol = TEAM_TAGS[w] + ' WINS', TEAM_COLORS[w]
        items += Text3D(verdict, (0, y - 100), 2.2, vcol, depth=3).pairs
        _present(items, hold=6.0)


# --------------------------------------------------------------------------
# Game
# --------------------------------------------------------------------------
# ba_meta export bascenev1.GameActivity
class StudioSoccerGame(bs.TeamGameActivity[Player, Team]):
    name = 'Studio Soccer'
    description = 'Run into the ball or punch it to score goals.'
    available_settings = [
        bs.IntSetting('Score to Win', min_value=1, default=7, increment=1),
        bs.IntChoiceSetting('Time Limit', choices=[
            ('None', 0), ('1 Minute', 60), ('2 Minutes', 120),
            ('5 Minutes', 300), ('8 Minutes', 480), ('10 Minutes', 600),
            ('20 Minutes', 1200)], default=300),
        bs.FloatChoiceSetting('Respawn Times', choices=[
            ('Shorter', 0.25), ('Short', 0.5), ('Normal', 1.0),
            ('Long', 2.0), ('Longer', 4.0)], default=1.0),
        bs.BoolSetting('Epic Mode', default=False),
    ]

    @classmethod
    def supports_session_type(cls, sessiontype) -> bool:
        return issubclass(sessiontype, bs.DualTeamSession)

    @classmethod
    def get_supported_maps(cls, sessiontype):
        maps = []
        try:
            classic = babase.app.classic
            for t in ('football', 'hockey'):
                for m in classic.getmaps(t):
                    if m not in maps:
                        maps.append(m)
        except Exception:
            pass
        if not maps:
            maps = ['Football Stadium', 'Hockey Stadium']
        if MAP_NAME not in maps and _map_registered():
            maps.insert(0, MAP_NAME)
        return maps

    def __init__(self, settings: dict) -> None:
        super().__init__(settings)
        shared = SharedObjects.get()
        self._epic = bool(settings['Epic Mode'])
        self._score_to_win = int(settings['Score to Win'])
        self._time_limit = float(settings['Time Limit'])
        self.slow_motion = self._epic
        self.default_music = (bs.MusicType.EPIC if self._epic
                              else bs.MusicType.HOCKEY)
        self._ball = None
        self._ball_spawn_pos = (0.0, 1.2, 0.0)
        self._resetting = False
        self._ended = False
        self._half_shown = False
        self._elapsed = 0
        self._board = None
        self._bc = Broadcast()
        self._ref = None
        self._score_regions: list = []
        self._tick_timer = None

        self.ball_material = bs.Material()
        self.ball_material.add_actions(actions=(
            ('modify_part_collision', 'friction', 0.35),
            ('modify_part_collision', 'collide', True)))
        self.ball_material.add_actions(
            conditions=('they_have_material', shared.pickup_material),
            actions=('modify_part_collision', 'collide', False))
        self.ball_material.add_actions(
            conditions=(('we_are_younger_than', 100), 'and',
                        ('they_have_material', shared.object_material)),
            actions=('modify_node_collision', 'collide', False))
        self.ball_material.add_actions(
            conditions=('they_have_material', shared.player_material),
            actions=('call', 'at_connect', self._ball_touched))
        self._score_region_material = bs.Material()
        self._score_region_material.add_actions(
            conditions=('they_have_material', self.ball_material),
            actions=(('modify_part_collision', 'collide', True),
                     ('modify_part_collision', 'physical', False),
                     ('call', 'at_connect', self._handle_score)))

    def get_instance_description(self):
        if self._score_to_win == 1:
            return 'Score a goal.'
        return 'Score ${ARG1} goals.', self._score_to_win

    def get_instance_description_short(self):
        if self._score_to_win == 1:
            return 'score a goal'
        return 'score ${ARG1} goals', self._score_to_win

    # ---- lifecycle ----
    def on_begin(self) -> None:
        super().on_begin()
        try:
            fp = self.map.get_flag_position(None)
            self._ball_spawn_pos = (fp[0], max(fp[1], 1.2), fp[2])
        except Exception:
            pass
        defs = self.map.defs
        self._score_regions = []
        for key in ('goal1', 'goal2'):
            self._score_regions.append(bs.NodeActor(bs.newnode('region', attrs={
                'position': defs.boxes[key][0:3],
                'scale': defs.boxes[key][6:9],
                'type': 'box',
                'materials': (self._score_region_material,)})))
        try:
            self._board = Board(self._score_to_win, self._time_limit > 0)
            self._board.set_scores(0, 0)
            self._board.set_clock(self._time_limit if self._time_limit > 0 else 0)
        except Exception:
            _err()
        try:
            hw = getattr(self.map, 'pitch_half_w', 4.6)
            self._ref = Referee((0.0, 2.6, -(hw + 2.8)), self._ball_pos)
        except Exception:
            _err()
        self._spawn_ball()
        self._tick_timer = bs.Timer(1.0, bs.WeakCall(self._tick), repeat=True)
        bs.timer(0.8, bs.Call(self._kickoff))

    def _kickoff(self) -> None:
        _snd('refWhistle')
        try:
            self._bc.kickoff()
        except Exception:
            _err()

    def on_team_join(self, team: Team) -> None:
        self._update_board()

    def _ball_pos(self):
        try:
            if self._ball and self._ball.node:
                return self._ball.node.position
        except Exception:
            pass
        return None

    # ---- ball ----
    def _spawn_ball(self) -> None:
        self._resetting = False
        self._ball = Ball(self, self._ball_spawn_pos)
        try:
            bs.emitfx(position=self._ball_spawn_pos, velocity=(0, 2, 0),
                      count=40, scale=1.2, spread=0.4, chunk_type='spark')
        except Exception:
            pass

    def _ball_touched(self) -> None:
        collision = bs.getcollision()
        try:
            ball = collision.sourcenode.getdelegate(Ball, True)
            player = collision.opposingnode.getdelegate(
                PlayerSpaz, True).getplayer(Player, True)
        except bs.NotFoundError:
            return
        ball.last_players_to_touch[player.team.id] = player
        ball.last_player = player

    # ---- scoring ----
    def _handle_score(self) -> None:
        if self._ball is None or self._ball.scored or self._ended:
            return
        ball = self._ball
        region = bs.getcollision().sourcenode
        index = 0
        for index, r in enumerate(self._score_regions):
            if region == r.node:
                break
        scoring_team = None
        for team in self.teams:
            if team.id == index:
                scoring_team = team
        if scoring_team is None:
            return
        ball.scored = True
        self._resetting = True
        scoring_team.score += 1
        scorer = ball.last_player
        own = False
        name = 'PLAYER'
        icon = None
        if scorer is not None:
            try:
                if scorer.exists():
                    own = scorer.team.id != scoring_team.id
                    name = scorer.getname(full=True, icon=False)
                    icon = scorer.sessionplayer.get_icon()
            except Exception:
                pass
        for player in scoring_team.players:
            try:
                if player.actor:
                    player.actor.handlemessage(bs.CelebrateMessage(2.0))
            except Exception:
                pass
        if self._ref:
            self._ref.cheer()
        self._update_board(pop=scoring_team.id)
        sa, sb = self._scores()
        clock = _clock_str(self._shown_time())
        _snd('cheer')
        _snd('refWhistle')
        try:
            bs.camerashake(intensity=2.0)
        except Exception:
            pass
        self._fireworks(index)
        try:
            self._bc.goal(name, icon, scoring_team.id, own, sa, sb, clock)
        except Exception:
            _err()
        if max(sa, sb) >= self._score_to_win:
            bs.timer(4.0, bs.Call(self.end_game))
            return
        bs.timer(3.4, bs.Call(self._after_goal_reset))
        if random.random() < RESULT_AFTER_GOAL_CHANCE:
            bs.timer(5.6, bs.Call(self._maybe_result))

    def _fireworks(self, goal_index: int) -> None:
        sign = 1.0 if goal_index == 1 else -1.0
        L = getattr(self.map, 'pitch_half_l', 8.0)
        for i in range(10):
            bs.timer(i * 0.22, bs.Call(self._burst, sign * L * 0.8))

    def _burst(self, x: float) -> None:
        try:
            bs.emitfx(position=(x + random.uniform(-2, 2), 2.0,
                                random.uniform(-3, 3)),
                      velocity=(0, 6, 0), count=random.randint(30, 60),
                      scale=1.3, spread=1.2, chunk_type='spark')
        except Exception:
            pass

    def _after_goal_reset(self) -> None:
        if self._ended:
            return
        if self._ball:
            self._ball.handlemessage(bs.DieMessage(immediate=True))
        self._spawn_ball()
        _snd('refWhistle', 0.7)

    def _maybe_result(self) -> None:
        if self._ended or self._resetting:
            return
        sa, sb = self._scores()
        try:
            self._bc.result(sa, sb, _clock_str(self._shown_time()))
        except Exception:
            _err()

    # ---- clock / board ----
    def _scores(self):
        a = b = 0
        for team in self.teams:
            if team.id == 0:
                a = team.score
            elif team.id == 1:
                b = team.score
        return a, b

    def _shown_time(self) -> float:
        if self._time_limit > 0:
            return max(0, self._time_limit - self._elapsed)
        return self._elapsed

    def _update_board(self, pop: int = -1) -> None:
        if self._board:
            a, b = self._scores()
            self._board.set_scores(a, b, pop)

    def _tick(self) -> None:
        if self._ended:
            return
        self._elapsed += 1
        if self._board:
            self._board.set_clock(self._shown_time())
        if self._time_limit > 0:
            if (not self._half_shown
                    and self._elapsed >= self._time_limit / 2
                    and not self._resetting):
                self._half_shown = True
                sa, sb = self._scores()
                try:
                    self._bc.result(sa, sb, _clock_str(self._shown_time()),
                                    title='HALF TIME')
                except Exception:
                    _err()
            if self._elapsed >= self._time_limit:
                self.end_game()

    # ---- game flow ----
    def handlemessage(self, msg):
        if isinstance(msg, bs.PlayerDiedMessage):
            super().handlemessage(msg)
            self.respawn_player(msg.getplayer(Player))
        elif isinstance(msg, BallDiedMessage):
            if not self._resetting and not self._ended:
                self._resetting = True
                bs.timer(1.5, bs.Call(self._after_goal_reset))
        else:
            return super().handlemessage(msg)
        return None

    def end_game(self) -> None:
        if self._ended:
            return
        self._ended = True
        sa, sb = self._scores()
        _snd('refWhistle')
        _snd('cheer')
        try:
            self._bc.final(sa, sb)
        except Exception:
            _err()
        results = bs.GameResults()
        for team in self.teams:
            results.set_team_score(team, team.score)
        bs.timer(5.0, bs.Call(self.end, results))


# --------------------------------------------------------------------------
# Map registration (also done at import time, so the plugin toggle is not needed)
# --------------------------------------------------------------------------
def _map_registered() -> bool:
    try:
        return MAP_NAME in babase.app.classic.maps
    except Exception:
        return False


def _register_map() -> None:
    try:
        if not _map_registered():
            bs.register_map(StudioPitch)
    except Exception:
        _err()


_register_map()


# ba_meta export babase.Plugin
class StudioFoot(babase.Plugin):
    def on_app_running(self) -> None:
        _register_map()
