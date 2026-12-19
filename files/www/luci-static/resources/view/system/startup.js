'use strict';
'require view';
'require rpc';
'require fs';
'require ui';
var ZWRT_ZH = {"Service Trim": "服务精简", "Detect": "检测", "Detecting...": "正在检测...", "Detection failed.": "检测失败。", "Disable selected": "禁用所选", "Enable selected": "启用所选", "Press Detect to check non-critical services.": "点击检测，检查未使用的非关键服务。", "Reason": "原因", "Select all": "全选", "Select none": "全不选", "Working...": "处理中...", "Nothing selected.": "未选择任何服务。", "Failed.": "失败。", "unused": "未使用", "used": "使用中", "boot": "开机", "running": "运行", "enabled": "已启用", "disabled": "已禁用", "yes": "是", "no": "否", "Detect non-critical services that are not in use and disable them. The detected list is editable: change any checkbox, or disable/enable a single service from its row. Re-enable any of them here at any time.": "检测未使用的非关键服务并禁用。列表可编辑：可改勾选，也可逐行禁用/启用，随时可在此重新启用。", "How to use: if you do not know which software a feature needs, select all and Enable selected so everything runs. Configure the feature you want and confirm it works, then come back here, Detect again, and Optimize: what the feature actually uses now shows as used, and the rest can be disabled safely.": "用法：不知道某功能需要什么软件时，先全选并启用所选让一切运行；配置好要用的功能并确认可用后，回来重新检测再优化：功能实际用到的会显示为使用中，其余可安全禁用。", "Unused services are pre-selected. Adjust the checkboxes freely before applying; critical services are never listed.": "未使用的服务已预选。应用前可自由调整勾选；关键服务永不列出。"};
function T(s) { return (((L.env && L.env.lang) || document.documentElement.lang || '').indexOf('zh') == 0 && ZWRT_ZH[s]) ? ZWRT_ZH[s] : _(s); }
function reasonText(s) {
	if (((L.env && L.env.lang) || document.documentElement.lang || '').indexOf('zh') != 0) return s;
	var map = [['not enabled in config','配置未启用'],['enabled in config','配置已启用'],['ad blocking enabled','广告拦截已启用'],['queue enabled','队列已启用'],['proxy enabled','代理已启用'],['driven by homeproxy','由 homeproxy 驱动'],['Athena LED display','雅典娜 LED 显示'],['config never modified since flashing','刷机后配置未修改'],['config never modified','配置未修改'],['no connections','无连接'],['client connection(s) now','个客户端连接'],['config modified','配置修改于'],['no config file','无配置文件'],['running and config modified','运行中且配置已修改'],['already disabled and not running','已禁用且未运行'],['check before disabling','禁用前请确认'],['no USB printer','无 USB 打印机'],['share configured','已配置共享'],['[firmware]','[固件]'],['[installed]','[自装]']];
	map.forEach(function(m) { s = s.split(m[0]).join(m[1]); });
	return s.replace(/(\d+)d ago/g, '$1天前');
}

// ZWRT overlay of luci-mod-system startup.js: upstream Initscripts and
// Local Startup tabs unchanged, plus a Service Trim tab (zwrt-trim).
// Re-sync when the luci feed changes the upstream original.

var isReadonlyView = !L.hasViewPermission() || null;

function trimTab() {
	var status = E('div', { 'class': 'alert-message' }, [ T('Press Detect to check non-critical services.') ]);
	var table = E('div');

	function boxes() {
		return Array.prototype.slice.call(table.querySelectorAll('input[type=checkbox]'));
	}
	function selected() {
		return boxes().filter(function(cb) { return cb.checked; })
			.map(function(cb) { return cb.value; });
	}
	function act(action, names) {
		if (!names.length) { ui.addNotification(null, E('p', T('Nothing selected.'))); return; }
		status.textContent = T('Working...');
		fs.exec('/usr/sbin/zwrt-trim', [ action ].concat(names)).then(function(res) {
			status.textContent = (res.stdout || '').trim().split('\n').join('; ');
			detect();
		}).catch(function() { status.textContent = T('Failed.'); });
	}
	function detect() {
		status.textContent = T('Detecting...');
		fs.exec('/usr/sbin/zwrt-trim', [ 'list' ]).then(function(res) {
			var rows = (res.stdout || '').trim().split('\n').filter(Boolean).map(function(line) {
				var p = line.split('|');
				var isTheme = p[0].indexOf('theme:') == 0;
				var enabled = p[1] == 'enabled';
				return E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td' }, isTheme ? [] : [
						E('input', { 'type': 'checkbox', 'value': p[0], 'checked': p[3] == 'unused' ? 'checked' : null })
					]),
					E('td', { 'class': 'td' }, [ E('strong', [ p[0] ]) ]),
					E('td', { 'class': 'td nowrap' }, [
						T(p[3]), E('br'),
						E('small', [ T('boot'), ': ', T(p[1]), ' · ', T('running'), ': ', T(p[2]) ])
					]),
					E('td', { 'class': 'td' }, [ E('small', [ reasonText(p[4] || '') ]) ]),
					E('td', { 'class': 'td nowrap cbi-section-actions' }, isTheme ? [] : [
						E('button', {
							'class': 'btn cbi-button-' + (enabled ? 'negative' : 'positive'),
							'click': function() { act(enabled ? 'disable' : 'enable', [ p[0] ]); }
						}, [ enabled ? _('Disable') : _('Enable') ])
					])
				]);
			});
			table.innerHTML = '';
			table.appendChild(E('table', { 'class': 'table' }, [
				E('tr', { 'class': 'tr table-titles' }, [
					E('th', { 'class': 'th' }, ''),
					E('th', { 'class': 'th' }, _('Service')),
					E('th', { 'class': 'th' }, _('Status')),
					E('th', { 'class': 'th' }, T('Reason')),
					E('th', { 'class': 'th nowrap cbi-section-actions' }, '')
				])
			].concat(rows)));
			status.textContent = T('Unused services are pre-selected. Adjust the checkboxes freely before applying; critical services are never listed.');
		}).catch(function() { status.textContent = T('Detection failed.'); });
	}

	return E('div', [
		E('p', [ T('Detect non-critical services that are not in use and disable them. The detected list is editable: change any checkbox, or disable/enable a single service from its row. Re-enable any of them here at any time.') ]),
		E('p', { 'class': 'cbi-section-descr' }, [ T('How to use: if you do not know which software a feature needs, select all and Enable selected so everything runs. Configure the feature you want and confirm it works, then come back here, Detect again, and Optimize: what the feature actually uses now shows as used, and the rest can be disabled safely.') ]),
		E('div', { 'class': 'cbi-page-actions', 'style': 'text-align:left' }, [
			E('button', { 'class': 'btn cbi-button-action important', 'click': detect }, [ T('Detect') ]), ' ',
			E('button', { 'class': 'btn', 'click': function() { boxes().forEach(function(cb) { cb.checked = true; }); } }, [ T('Select all') ]), ' ',
			E('button', { 'class': 'btn', 'click': function() { boxes().forEach(function(cb) { cb.checked = false; }); } }, [ T('Select none') ]), ' ',
			E('button', { 'class': 'btn cbi-button-negative', 'click': function() { act('disable', selected()); } }, [ T('Disable selected') ]), ' ',
			E('button', { 'class': 'btn cbi-button-positive', 'click': function() { act('enable', selected()); } }, [ T('Enable selected') ])
		]),
		status,
		table
	]);
}

return view.extend({
	callRcList: rpc.declare({
		object: 'rc',
		method: 'list',
		expect: { '': {} }
	}),

	callRcInit: rpc.declare({
		object: 'rc',
		method: 'init',
		params: [ 'name', 'action' ]
	}),

	load: function() {
		return Promise.all([
			L.resolveDefault(fs.read('/etc/rc.local'), ''),
			this.callRcList()
		]);
	},

	handleAction: function(name, action, ev) {
		return this.callRcInit(name, action).then(function(ret) {
			if (ret)
				throw _('Command failed');
			return true;
		}).catch(function(e) {
			ui.addNotification(null, E('p', _('Failed to execute "/etc/init.d/%s %s" action: %s').format(name, action, e)));
		});
	},

	handleEnableDisable: function(name, isEnabled, ev) {
		return this.handleAction(name, isEnabled ? 'disable' : 'enable', ev).then(L.bind(function(name, isEnabled, btn) {
			btn.parentNode.replaceChild(this.renderEnableDisable({ name: name, enabled: isEnabled }), btn);
		}, this, name, !isEnabled, ev.currentTarget));
	},

	handleRcLocalSave: function(ev) {
		var value = (document.querySelector('textarea').value || '').trim().replace(/\r\n/g, '\n') + '\n';
		return fs.write('/etc/rc.local', value).then(function() {
			document.querySelector('textarea').value = value;
			ui.addNotification(null, E('p', _('Contents have been saved.')), 'info');
		}).catch(function(e) {
			ui.addNotification(null, E('p', _('Unable to save contents: %s').format(e.message)));
		});
	},

	renderEnableDisable: function(init) {
		return E('button', {
			'class': 'btn cbi-button-%s'.format(init.enabled ? 'positive' : 'negative'),
			'click': ui.createHandlerFn(this, 'handleEnableDisable', init.name, init.enabled),
			'disabled': isReadonlyView
		}, init.enabled ? _('Enabled') : _('Disabled'));
	},

	render: function(data) {
		var rcLocal = data[0],
		    initList = data[1],
		    rows = [], list = [];

		var table = E('table', { 'class': 'table' }, [
			E('tr', { 'class': 'tr table-titles' }, [
				E('th', { 'class': 'th' }, _('Start priority')),
				E('th', { 'class': 'th' }, _('Initscript')),
				E('th', { 'class': 'th nowrap cbi-section-actions' })
			])
		]);

		for (var init in initList)
			if (initList[init].start < 100)
				list.push(Object.assign({ name: init }, initList[init]));

		list.sort(function(a, b) {
			if (a.start != b.start)
				return a.start - b.start;
			return a.name > b.name;
		});

		for (var i = 0; i < list.length; i++) {
			rows.push([
				'%02d'.format(list[i].start),
				list[i].name,
				E('div', [
					this.renderEnableDisable(list[i]),
					E('button', {
						'class': 'btn cbi-button-action',
						'click': ui.createHandlerFn(this, 'handleAction', list[i].name, 'start'),
						'disabled': isReadonlyView
					}, _('Start', 'daemon start action')),
					E('button', {
						'class': 'btn cbi-button-action',
						'click': ui.createHandlerFn(this, 'handleAction', list[i].name, 'restart'),
						'disabled': isReadonlyView
					}, _('Restart', 'daemon restart action')),
					E('button', {
						'class': 'btn cbi-button-action',
						'click': ui.createHandlerFn(this, 'handleAction', list[i].name, 'reload'),
						'disabled': isReadonlyView
					}, _('Reload', 'daemon reload action')),
					E('button', {
						'class': 'btn cbi-button-action',
						'click': ui.createHandlerFn(this, 'handleAction', list[i].name, 'stop'),
						'disabled': isReadonlyView
					}, _('Stop', 'daemon stop action'))
				])
			]);
		}

		cbi_update_table(table, rows);

		var view = E('div', {}, [
			E('h2', _('Startup')),
			E('div', {}, [
				E('div', { 'class': 'cbi-section', 'data-tab': 'init', 'data-tab-title': _('Initscripts') }, [
					E('p', {}, _('You can enable or disable installed init scripts here. Changes will be applied after a device reboot.<br /><strong>Warning: If you disable essential init scripts like "network", your device might become inaccessible!</strong>')),
					table
				]),
				E('div', { 'class': 'cbi-section', 'data-tab': 'rc', 'data-tab-title': _('Local Startup') }, [
					E('p', {}, _('This is the content of /etc/rc.local. Insert your own commands here (in front of \'exit 0\') to execute them at the end of the boot process.')),
					E('p', {}, E('textarea', {
						'style': 'width:100%',
						'rows': 20,
						'disabled': isReadonlyView
					}, [ (rcLocal != null ? rcLocal : '') ])),
					E('div', { 'class': 'cbi-page-actions' }, [
						E('button', {
							'class': 'btn cbi-button-save',
							'click': ui.createHandlerFn(this, 'handleRcLocalSave'),
							'disabled': isReadonlyView
						}, _('Save'))
					])
				]),
				E('div', { 'class': 'cbi-section', 'data-tab': 'trim', 'data-tab-title': T('Service Trim') }, [
					trimTab()
				])
			])
		]);

		ui.tabs.initTabGroup(view.lastElementChild.childNodes);

		return view;
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
