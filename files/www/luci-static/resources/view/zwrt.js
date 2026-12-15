'use strict';
'require view';
'require form';
'require uci';
'require fs';

return view.extend({
	load: function() { return uci.load('zwrt'); },
	render: function() {
		var m = new form.Map('zwrt', _('USB mode'),
			_('USB 3.0 interferes with 2.4 GHz WiFi. Default is USB 2.0; switch to USB 3.0 for faster storage transfers.'));
		var s = m.section(form.NamedSection, 'usb', 'usb');
		var o = s.option(form.ListValue, 'mode', _('USB mode'));
		o.value('usb2', 'USB 2.0');
		o.value('usb3', 'USB 3.0');
		o.default = 'usb2';
		o.onchange = function() {
			return m.save().then(function() {
				return fs.exec('/etc/init.d/zwrt-boot', [ 'reload' ]);
			});
		};
		return m.render();
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
