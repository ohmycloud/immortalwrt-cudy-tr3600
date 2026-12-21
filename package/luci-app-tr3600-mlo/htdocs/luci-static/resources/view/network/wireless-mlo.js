'use strict';
'require form';
'require rpc';
'require uci';
'require view';

const bandNames = { '2g': '2.4 GHz', '5g': '5 GHz' };
const encoder = new TextEncoder();
const getStatus = rpc.declare({ object: 'tr3600.wifi7', method: 'status' });

function list(value) {
	return Array.isArray(value) ? value : String(value ?? '').trim().split(/\s+/).filter(Boolean);
}

function enabled(value) {
	return /^(?:1|on|yes|true)$/i.test(value);
}

function fitsWirelessField(value, min, max) {
	const size = encoder.encode(value).length;
	return size >= min && size <= max && !/[\r\n\0]/.test(value);
}

function availableChannel(radio, channels, width) {
	const automatic = !Number(radio.channel);
	const scanList = list(radio.channels).map(Number);
	const usable = new Map(channels.filter(channel => channel.allowed &&
		!(automatic && enabled(radio.acs_exclude_dfs) && channel.dfs) &&
		!(width >= 80 && channel.no_80) && !(width === 160 && channel.no_160))
		.map(channel => [channel.channel, channel]));

	return [...usable.values()].some(primary => {
		const channel = primary.channel;
		if (automatic ? scanList.length && !scanList.includes(channel) : channel !== Number(radio.channel))
			return false;
		if (width === 20)
			return true;
		if (radio.band === '2g' && width === 40) {
			const above = (automatic || channel < 7) && !primary.no_40_above && usable.has(channel + 4);
			const below = (automatic || channel >= 7) && !primary.no_40_below && usable.has(channel - 4);
			return above || below;
		}

		// These are the 5 GHz channel blocks supported by the hostapd generator.
		const base = [36, 100, 149].find((start, index) => channel >= start &&
			channel <= [64, 144, 177][index] && (channel - start) % 4 === 0);
		if (base == null)
			return false;
		const count = width / 20;
		const start = base + count * 4 * Math.floor((channel - base) / (count * 4));
		if (width === 40 && (channel === start ? primary.no_40_above : primary.no_40_below))
			return false;
		return Array.from({ length: count }, (_, i) => start + i * 4).every(subchannel => usable.has(subchannel));
	});
}

function isPair(names, radios, status) {
	if (names.length !== 2 || new Set(names).size !== 2)
		return false;
	const [first, second] = names.map(name => radios.get(name));
	const [a, b] = names.map(name => status[name]?.capabilities);
	return first && second && first.band !== second.band && a?.phy && a.phy === b?.phy &&
		Number.isInteger(a.index) && Number.isInteger(b.index) && a.index !== b.index;
}

function radioReady(name, radios, status) {
	const radio = radios.get(name);
	const capabilities = status[name]?.capabilities;
	return radio && !enabled(radio.disabled) &&
		capabilities?.widths.some(width => radio.htmode === `EHT${width}` &&
			availableChannel(radio, capabilities.channels, width));
}

function linkStatus(sid, snapshot) {
	if (enabled(uci.get('wireless', sid, 'disabled')))
		return E('em', _('Disabled'));
	if (!snapshot.runtime_available)
		return E('em', _('Status unavailable'));

	const ap = snapshot.access_points?.[sid];
	if (!ap?.links?.length)
		return E('em', _('No active MLO links'));

	const rows = ap.links.map(link => {
		const details = [bandNames[link.band], _('Channel %d').format(link.channel)];
		if (link.width)
			details.push(_('%s MHz').format(link.width));
		if (link.puncturing)
			details.push(_('Puncturing active'));
		return E('div', { title: link.bssid ?? '' }, details.join(' · '));
	});
	if (ap.address)
		rows.push(E('small', {}, _('MLD address %s').format(ap.address)));
	return E('div', {}, rows);
}

return view.extend({
	load() {
		return Promise.all([
			uci.load(['wireless', 'network']),
			L.resolveDefault(getStatus(), {}),
		]);
	},

	render([, snapshot]) {
		const status = snapshot.radios ?? {};
		const radios = new Map(uci.sections('wireless', 'wifi-device')
			.filter(radio => radio.type === 'mac80211' && Object.hasOwn(bandNames, radio.band))
			.map(radio => [radio['.name'], radio]));
		const networks = uci.sections('network', 'interface').filter(net => net['.name'] !== 'loopback');
		const hasLan = networks.some(net => net['.name'] === 'lan');
		const candidates = [...radios.keys()].filter(name => status[name]?.capabilities);
		const pair = candidates.flatMap(a => candidates.filter(b =>
			radios.get(a).band === '2g' && isPair([a, b], radios, status)).map(b => [a, b]))[0];

		const map = new form.Map('wireless', _('Wi-Fi 7'), E('p', {}, [
			_('Set the operating channel and country under Wireless. Save both EHT radio settings before enabling an MLO access point.'),
			' ', E('a', { href: L.url('admin/network/wireless') }, _('Wireless settings')),
		]));

		for (const [name, radio] of radios) {
			const radioState = status[name];
			const caps = radioState?.capabilities;
			const radioSection = map.section(form.NamedSection, name, 'wifi-device',
				'%s (%s)'.format(bandNames[radio.band], name));
			const state = radioSection.option(form.DummyValue, '_state', _('Radio status'));
			state.cfgvalue = () => {
				if (enabled(radio.disabled))
					return _('Disabled');
				if (!radioState)
					return _('Status unavailable');
				if (radioState?.pending)
					return _('Starting or changing channel');
				if (radioState?.failed)
					return _('Radio setup failed');
				if (radioState?.up)
					return _('Active');
				return _('Inactive');
			};

			const width = radioSection.option(form.ListValue, 'htmode', _('Channel width'));
			width.rmempty = !radio.htmode;
			const modes = caps?.widths.map(value => `EHT${value}`) ?? [];
			if (!modes.includes(radio.htmode)) {
				if (radio.htmode)
					width.value(radio.htmode, _('Current setting (%s)').format(radio.htmode));
				else
					width.value('', _('Current setting'));
			}
			for (const value of caps?.widths ?? [])
				width.value(`EHT${value}`, _('Wi-Fi 7 · %d MHz').format(value));
			width.readonly = !modes.length || null;
			width.validate = (sid, value) => value === (radio.htmode ?? '') ||
				(modes.includes(value) && availableChannel(radio, caps.channels, Number(value.slice(3)))) ||
				_('This width needs an available channel block. Check Wireless for the channel, country and DFS settings.');

			if (!caps)
				continue;
			const capabilities = radioSection.option(form.DummyValue, '_caps', _('Driver capabilities'));
			capabilities.cfgvalue = () => {
				const values = [_('Up to %d MHz').format(Math.max(...caps.widths))];
				if (caps.qam4096)
					values.push('4096-QAM');
				if (caps.mu_beamforming)
					values.push('MU-MIMO');
				return values.join(' · ');
			};

			for (const [supported, key, label] of [
				[caps.su_beamforming, 'eht_su_beamformer', _('Wi-Fi 7 single-user beamforming')],
				[caps.mu_beamforming, 'eht_mu_beamformer', _('Wi-Fi 7 multi-user beamforming')],
			]) {
				if (supported) {
					const option = radioSection.option(form.Flag, key, label);
					option.default = '1';
					option.rmempty = false;
					option.retain = true;
					option.depends('htmode', /^EHT/);
				}
			}
		}

		const section = map.section(form.GridSection, 'wifi-iface', _('MLO access points'), pair ? null :
			_('MLO needs two Wi-Fi 7 radios on the same wireless device. Check the radio configuration and driver status.'));
		section.anonymous = true;
		section.addremove = true;
		section.addbtntitle = _('Add MLO access point');
		section.filter = sid => uci.get('wireless', sid, 'mode') === 'ap' && enabled(uci.get('wireless', sid, 'mlo'));
		section.renderSectionAdd = function(...args) {
			return pair ? form.GridSection.prototype.renderSectionAdd.apply(this, args) : E('div');
		};
		section.handleAdd = function() {
			if (!pair)
				return;
			const sid = uci.add('wireless', 'wifi-iface');
			const settings = {
				mode: 'ap', mlo: '1', encryption: 'sae', ieee80211w: '2',
				gcmp256: '1', sae_ext_key: '1', device: pair,
				disabled: pair.every(name => radioReady(name, radios, status)) ? '0' : '1',
			};
			if (hasLan)
				settings.network = 'lan';
			for (const [key, value] of Object.entries(settings))
				uci.set('wireless', sid, key, value);
			this.map.addedSection = sid;
			return this.renderMoreOptionsModal(sid);
		};

		let column = section.option(form.DummyValue, '_ssid', _('SSID'));
		column.modalonly = false;
		column.textvalue = sid => E('span', {}, uci.get('wireless', sid, 'ssid') ?? '');
		column = section.option(form.DummyValue, '_configured_radios', _('Configured radios'));
		column.modalonly = false;
		column.textvalue = sid => E('span', {}, list(uci.get('wireless', sid, 'device'))
			.map(name => bandNames[radios.get(name)?.band] ?? name).join(' + '));
		column = section.option(form.DummyValue, '_links', _('Active links'));
		column.modalonly = false;
		column.textvalue = sid => linkStatus(sid, snapshot);

		section.addModalOptions = function(modal, sid) {
			const ssid = modal.option(form.Value, 'ssid', _('SSID'));
			ssid.rmempty = false;
			ssid.validate = (id, value) => fitsWirelessField(value, 1, 32) || _('Enter an SSID between 1 and 32 bytes.');

			const links = modal.option(form.MultiValue, 'device', _('Radios'));
			const saved = list(uci.get('wireless', sid, 'device'));
			for (const name of new Set([...candidates, ...saved]))
				links.value(name, `${name} (${bandNames[radios.get(name)?.band] ?? _('Unavailable')})`);
			links.rmempty = false;
			links.cfgvalue = id => list(uci.get('wireless', id, 'device'));
			links.validate = (id, value) => isPair(list(value), radios, status) ||
				(list(value).length === saved.length && list(value).every((name, i) => name === saved[i])) ||
				_('Choose one 2.4 GHz and one 5 GHz radio on the same wireless device.');

			const bridge = modal.option(form.MultiValue, 'network', _('Network'));
			const bound = list(uci.get('wireless', sid, 'network'));
			for (const name of new Set([...networks.map(net => net['.name']), ...bound]))
				bridge.value(name);

			if (/^sae(?:\+|$)/.test(uci.get('wireless', sid, 'encryption'))) {
				const passphrase = modal.option(form.Value, 'key', _('WPA3 passphrase'));
				passphrase.password = true;
				passphrase.rmempty = false;
				passphrase.validate = (id, value) => fitsWirelessField(value, 8, 63) ||
					_('Enter a WPA3 passphrase between 8 and 63 bytes.');
				for (const [key, label] of [
					['gcmp256', _('GCMP-256 pairwise cipher')],
					['sae_ext_key', _('SAE extended key')],
				]) {
					const security = modal.option(form.Flag, key, label);
					security.rmempty = false;
				}
			}

			const toggle = modal.option(form.Flag, 'disabled', _('Enabled'));
			toggle.enabled = '0';
			toggle.disabled = '1';
			toggle.rmempty = false;
			toggle.cfgvalue = id => enabled(uci.get('wireless', id, 'disabled')) ? '1' : '0';
			toggle.validate = function(id) {
				if (this.formvalue(id) !== this.enabled)
					return true;
				const selected = list(links.formvalue(id) ?? links.cfgvalue(id));
				return (isPair(selected, radios, status) && selected.every(name => radioReady(name, radios, status))) ||
					_('Enable both radios and save a supported EHT channel width for each radio before enabling MLO.');
			};
			toggle.parse = function(id) {
				this.getUIElement(id)?.triggerValidation();
				return form.Flag.prototype.parse.call(this, id);
			};
		};

		return map.render();
	},
});
