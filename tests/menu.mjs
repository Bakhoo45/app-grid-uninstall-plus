import {readFileSync} from 'node:fs';
import {strict as assert} from 'node:assert';
import {setImmediate as tick} from 'node:timers/promises';
const files = ['notifications','systemAppGuard','confirmDialog','uninstallManager','appGridMenu','extension'];
const source = files.map(name => readFileSync(new URL('../' + name + '.js', import.meta.url), 'utf8')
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
class Box extends Widget {
    constructor(){super(); choices.push(this);}
    getLabelActor(){return this;}
}
class Note extends Signal {
    constructor(values){super();Object.assign(this,values);}
}
const sourceTray = {addNotification(note){messages.push(note);note.acknowledged=true;}};

const deps = {
    Extension: class {getSettings(){return {get_boolean:()=>allow, get_strv:()=>[]};}},
    St:{PolicyType:{NEVER:2,AUTOMATIC:1}, ScrollView:Widget, BoxLayout:Widget, Label:Widget},
    CheckBox:{CheckBox:Box}, GLib:{get_home_dir:()=>'/home/test'},
    MessageTray:{Notification:Note,getSystemSource:()=>sourceTray},
    Pango:{WrapMode:{WORD_CHAR:2},EllipsizeMode:{NONE:0}},
    Clutter:{KEY_Escape:1,Orientation:{VERTICAL:1}}, Config:{PACKAGE_VERSION:'50.1'}, log(){},
    Main:{notify(){}, notifyError(){failures++;}, overview:{hide(){}}},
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
const Extension = Function(...Object.keys(deps),source+'\nreturn AppGridUninstallExtension;')(...Object.values(deps));
const original = Icon.prototype.popupMenu;
const ext = new Extension();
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
console.log('PASS menu, duplicate prevention, protection, cancel, confirm, disabled format notification lifecycle, optional data and clean teardown');
