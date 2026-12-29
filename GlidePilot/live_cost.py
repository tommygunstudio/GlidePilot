"""Local estimate of Live time plus reported Responses usage at Standard rates."""
import re

from action_models import TERRA, SOL, ASTRA, short_name
import host
from action_provider import HAIKU, SONNET, OPUS

ALERT_FILE = host.DATA / 'spend-alert.txt'
ALERT_MENU = 'Show alert at estimated $2 per session'
VIDEO_CENTS_PER_MINUTE = 7
# https://developers.openai.com/api/docs/pricing
RATE = {TERRA: 1, SOL: 2, ASTRA: 8}
FINAL = ('response.completed', 'response.done', 'response.failed',
         'response.cancelled', 'response.incomplete')


def count(value):
    if type(value) is not int or not 0 <= value <= 100_000_000:
        raise ValueError
    return value


def price(model, usage):
    """Return cost in 1/20 microdollars. Cache reads and writes are disjoint."""
    total = count(usage['input_tokens'])
    output = count(usage['output_tokens'])
    detail = usage.get('input_tokens_details') or {}
    cached = count(detail.get('cached_tokens', 0))
    writes = count(detail.get('cache_write_tokens', 0))
    split = detail.get('cache_write_tokens_details') or {}
    long_write = count(split.get('ttl_12h_tokens', 0))
    short_write = count(split.get('ttl_30m_tokens', writes - long_write))
    if short_write + long_write != writes or cached + writes > total:
        raise ValueError
    base = 20 * (total - cached - writes) + cached + 25 * short_write + 50 * long_write
    extended = total > 272_000
    units = RATE[model] * (base * (2 if extended else 1) + output * (150 if extended else 100))
    return units, dict(input_tokens=total, output_tokens=output, cached_tokens=cached,
                       write_tokens=writes, long_writes=long_write,
                       ordinary_tokens=total-cached-writes,
                       partial='cached_tokens' not in detail or bool(writes and not split))


def claude_price(model, usage):
    """Hundredths of a microdollar. Anthropic reports three disjoint input counts."""
    base = count(usage['input_tokens'])
    reads = count(usage.get('cache_read_input_tokens', 0))
    writes = count(usage.get('cache_creation_input_tokens', 0))
    output = count(usage['output_tokens'])
    total = base + reads + writes
    rates = {HAIKU: (10, 12.5, 1, 50) if total <= 100_000 else (50, 62.5, 5, 250),
             SONNET: (200, 250, 10, 1000), OPUS: (400, 500, 20, 2000)}
    units = sum(n*r for n,r in zip((base, writes, reads, output), rates[model]))
    return units, dict(input_tokens=total, output_tokens=output, cached_tokens=reads,
                       write_tokens=writes, ordinary_tokens=base)


class Estimate:
    def __init__(self, log, alert=False):
        self.log, self.alert = log, alert
        self.seen, self.missing, self.pending = set(), set(), set()
        self.last_model = {}
        self.units = 0
        self.claude_units = None
        self.partial = False

    def observe(self, event, *, worker=0):
        kind = event.get('type')
        if kind != 'response.created' and kind not in FINAL:
            return
        response = event.get('response') or {}
        rid = (event.get('response_id') or response.get('id')) if isinstance(response, dict) else None
        if not isinstance(rid, str) or not rid:
            self.partial = True
            return
        if rid in self.seen:
            return
        if kind == 'response.created':
            self.pending.add(rid)
            return
        self.pending.discard(rid)
        try:
            model = re.sub(r'-\d{4}-\d{2}-\d{2}$', '', response['model'])
            units, info = price(model, response['usage'])
        except (ValueError, KeyError, TypeError, AttributeError):
            if rid not in self.missing:
                self.log('cost.missing')
                self.missing.add(rid)
            return
        self.seen.add(rid)
        self.missing.discard(rid)
        self.units += units
        self.partial |= info['partial']
        target=short_name(model).lower()
        self.log('cost.usage', worker=worker, target=target, **info)
        if worker:
            first=self.last_model.get(worker)!=model
            self.last_model[worker]=model
            # A tenth of a dollar for one first response is a useful local
            # signal. This is not a spending cap and never stops a request.
            if first and units>=2_000_000:
                self.log('cost.restart',worker=worker,target=target,
                         input_tokens=info['input_tokens'],cached_tokens=info['cached_tokens'])
                return True
        return False

    def claude(self, model, usage, token, worker):
        self.pending.discard(token)
        if token in self.seen:
            return
        try:
            units, info = claude_price(model, usage)
        except (KeyError, ValueError, TypeError, AttributeError):
            self.partial = True
            self.log('cost.missing', provider='anthropic')
            return
        self.seen.add(token)
        self.claude_units = (self.claude_units or 0) + units
        self.log('cost.usage', provider='anthropic', target=model.split('-')[1], worker=worker, **info)

    def speech_check(self, duration_ms):
        # GPT-Transcribe $0.0045 per minute, in 1/20 microdollars.
        self.units += round(count(duration_ms)*1.5)

    def search(self, model, body):
        # One cent per native search plus reported model tokens, in each provider's units.
        usage=body.get('usage',{})
        try:
            if model in (OPUS, SONNET, HAIKU):
                fee,info=claude_price(model,usage)
                # A text-only reply can omit server_tool_use. Still account
                # for the model tokens, without inventing a paid search.
                if 'server_tool_use' in usage:
                    searches=count(usage['server_tool_use']['web_search_requests'])
                else:
                    searches=sum(row.get('type')=='web_search_tool_result' for row in body.get('content',[]))
                    self.partial=True
                self.claude_units=(self.claude_units or 0)+fee+searches*1_000_000
            else:
                fee,info=price(model,usage)
                searches=sum(row['type']=='web_search_call' for row in body['output'])
                self.units+=fee+searches*200_000
                self.partial |= info['partial']
            self.log('research.usage',count=searches,target=model.split('-')[1] if model!=TERRA else 'terra',
                     input_tokens=info['input_tokens'],output_tokens=info['output_tokens'])
        except (ValueError,KeyError,TypeError,AttributeError):
            self.partial=True
            self.log('cost.missing')

    def stats(self, seconds):
        # Round only the combined total. No stopping or changing the time limit.
        amount = self.units * 60 + seconds * VIDEO_CENTS_PER_MINUTE * 200_000
        split = {}
        if self.claude_units is not None:
            split = dict(openai=amount/1_200_000_000, claude=self.claude_units/100_000_000)
            amount += self.claude_units * 12
        cents = int((amount + 6_000_000) // 12_000_000)
        return dict(estimate=f'≈${cents//100}.{cents%100:02d}',
                    partial=self.partial or bool(self.missing or self.pending),
                    alert=self.alert and amount >= 200 * 12_000_000, **split)
