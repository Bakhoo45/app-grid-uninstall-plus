import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {setImmediate as tick} from 'node:timers/promises';
const shellVersion = process.argv[2] || '50';
const major = parseInt(shellVersion);
const legacy = major < 45;
const base = process.argv[3] ? new URL('file://' + process.argv[3] + '/') : new URL('../', import.meta.url);
const files = ['notifications','systemAppGuard','confirmDialog','uninstallManager','appGridMenu','extension'];
const code = name => readFileSync(new URL(name + '.js', base), 'utf8');
const source = files.map(name => code(name)
    .replace(/^import .*$/gm, '').replace(/export (default )?/g, '')).join('\n');
let last, removed = 0, failures = 0;
class Signal {
    callbacks = new Map();
    connect(name, fn) { this.callbacks.set(name,fn); return name; }
    emit(name) { this.callbacks.get(name)?.(); }
    disconnect(name) { this.callbacks.delete(name); }
    destroy() { this.emit('destroy'); this.destroyed = true; }
}
class Item extends Signal {
    constructor(label) { super(); this.label = {text: label, set_text(text){this.text = text;}}; }
    setSensitive(value) { this.sensitive = value; }
}
class Modal extends Signal {
    buttons = [];
    contentLayout = {add_child(){}};
    addButton(obj) { this.buttons.push(obj); return {add_style_class_name(){}}; }
    open() { last = this; return true; }
    close() { this.emit('closed'); this.destroy(); }
}
class Icon {
    constructor(id) {
        this.app = {get_id:()=>id+'.desktop', get_name:()=>id,
                    get_app_info:()=>({should_show:()=>true})};
        this.items=[];
        this._menu = {addMenuItem:item=>this.items.push(item)};
    }
    popupMenu() { return false; }
}
let allow = true, dismiss = false, reject = false, selected = null, extras = [];
const messages = [], choices = [];
class Widget extends Signal {
    clutter_text = {};
    set_child(){}
    add_child(){}
}
class Scroll extends Widget {
    constructor() {
        super();
        this.set_child = major >= 46 ? () => {} : undefined;
        this.add_actor = major < 46 ? () => {} : undefined;
    }
}
class Layout extends Widget {
    constructor(properties){
        super();
        if (major < 48) {
            assert.equal(properties.vertical,true);
            assert.equal(properties.orientation,undefined);
        } else {
            assert.equal(properties.orientation,1);
            assert.equal(properties.vertical,undefined);
        }
    }
}
class Box extends Widget {
    constructor(){super(); choices.push(this);}
    getLabelActor(){return this;}
}
class ClassicNote extends Signal {
    constructor(source, title, body) {super(); this.source = source; this.update(title,body);}
    setTransient(value){this.isTransient=value;}
    update(title, body){this.title=title;this.body=body;}
}
class ClassicSource {
    showNotification(note) {
        note.acknowledged=false;
        if (!messages.includes(note)) messages.push(note);
    }
}
class Note extends Signal {
    constructor(values){super();Object.assign(this,values);}
}
const sourceTray = {addNotification(note){messages.push(note);note.acknowledged=true;}};

const deps = {
    Extension: class {getSettings(){return {get_boolean:()=>allow, get_strv:()=>[]};}},
    St:{PolicyType:{NEVER:2,AUTOMATIC:1}, ScrollView:Scroll, BoxLayout:Layout, Label:Widget},
    CheckBox:{CheckBox:Box}, GLib:{get_home_dir:()=>'/home/test'},
    MessageTray:major >= 46 ? {Notification:Note,getSystemSource:()=>sourceTray} : {Notification:ClassicNote,Source:ClassicSource},
    Pango:{WrapMode:{WORD_CHAR:2},EllipsizeMode:{NONE:0}},
    Clutter:{KEY_Escape:1,Orientation:{VERTICAL:1}}, Config:{PACKAGE_VERSION:shellVersion}, log(){},
    Main:{messageTray:{add(){}},notify(){}, notifyError(){failures++;}, overview:{hide(){}}},
    AppDisplay:{AppIcon:Icon}, PopupMenu:{PopupSeparatorMenuItem:Item, PopupMenuItem:Item},
    Dialog:{MessageDialogContent:class{}}, ModalDialog:{ModalDialog:Modal},
    PackageDetector:class {
        async inspect(){return {kind:'snap',target:'demo',scope:'Snap',detail:'demo',action:'Uninstall',optional:extras};}
        async remove(plan, indexes){
            selected = indexes;
            if (dismiss) messages.at(-1).destroy();
            if (reject) throw new Error('Removal failed');
            removed++; return {success:true,count:indexes.length};
        }
    },
};
function legacyInstance() {
    const registry = {packageDetector:{PackageDetector:deps.PackageDetector}};
    const settings = new deps.Extension().getSettings();
    const extension = {imports:registry, path:'/tmp/fixture', metadata:{'settings-schema':'test'}};
    let bound = 0;
    settings.bind = () => { bound++; };
    class Grid {
        attach(){}
        show_all(){assert.equal(major,3);}
    }
    if (major >= 40) delete Grid.prototype.show_all;
    const imports = {
        misc:{config:deps.Config, extensionUtils:{getCurrentExtension:()=>extension,getSettings:()=>settings}},
        ui:{messageTray:deps.MessageTray,main:deps.Main,checkBox:deps.CheckBox,appDisplay:deps.AppDisplay,
            popupMenu:deps.PopupMenu,dialog:deps.Dialog,modalDialog:deps.ModalDialog},
        gi:{Clutter:deps.Clutter,St:deps.St,GLib:deps.GLib,Pango:deps.Pango,Gio:{SettingsBindFlags:{DEFAULT:0}},
            Gtk:{Grid,Label:Widget,Switch:Widget,Align:{CENTER:1}}},
    };
    function load(name, symbol) {
        return Function('imports','log','logError',code(name)+'\nreturn '+symbol+';')(imports,deps.log,e=>{throw e;});
    }
    for (const [name, key] of Object.entries({
        notifications:'RemovalNotice',systemAppGuard:'SystemAppGuard',confirmDialog:'ask',
        uninstallManager:'UninstallManager',appGridMenu:'AppGridMenuPatcher',
    })) registry[name] = {[key]:load(name,key)};
    assert.equal(typeof load('packageDetector','PackageDetector'),'function');
    load('prefs','buildPrefsWidget')();
    assert.equal(bound,9);
    return load('extension','init')();
}
const Extension = legacy ? null : Function(...Object.keys(deps),source+'\nreturn AppGridUninstallExtension;')(...Object.values(deps));
const original = Icon.prototype.popupMenu;
const ext = legacy ? legacyInstance() : new Extension();
ext.enable();
const icon = new Icon('demo');
icon.popupMenu();
icon.popupMenu();
assert.equal(icon.items.length, 2);
const item = icon.items[1];
assert.equal(item.label.text, 'Uninstall…');
const system = new Icon('org.gnome.Settings');
system.popupMenu();
assert.equal(system.items[1].sensitive,false);
item.emit('activate');
await tick();
assert.equal(last.buttons[0].label, 'Cancel');
last.buttons[0].action();
await tick();
assert.equal(removed,0);
item.emit('activate');
await tick();
last.buttons[1].action();
await tick();
assert.equal(removed,1);
assert.equal(messages.length,1);
assert.equal(messages[0].title,'demo removed');
assert.equal(messages[0].isTransient,false);
assert.equal(messages[0].acknowledged,false);
assert.deepEqual(selected,[]);
dismiss = true;
reject = true;
item.emit('activate');
await tick();
last.buttons[1].action();
await tick();
assert.equal(messages.length,3);
assert.equal(messages.at(-1).body,'Removal failed');
assert.equal(messages[1].destroyed,true);
dismiss = false;
reject = false;
extras = [{label:'Cache',path:'/home/test/.cache/demo'}];
item.emit('activate');
await tick();
choices[0].checked=true;
choices[0].emit('clicked');
last.buttons[1].action();
await tick();
assert.equal(last.buttons[1].label,'Confirm removal');
assert.equal(removed,1);
last.buttons[1].action();
await tick();
assert.equal(removed,2);
assert.deepEqual(selected,[0]);
allow=false;
item.emit('activate');
await tick();
assert.equal(last.buttons.length,1);
last.buttons[0].action();
await tick();
allow=true;
item.emit('activate');
await tick();
ext.disable();
await tick();
assert.equal(removed,2);
assert.equal(failures,0);
assert.equal(Icon.prototype.popupMenu,original);
assert.equal(item.destroyed,true);
console.log('PASS simulated GNOME Shell',shellVersion,'menu, protection, confirmation, notification and teardown');
