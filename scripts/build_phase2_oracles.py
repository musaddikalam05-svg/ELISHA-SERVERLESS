"""Offline, source-derived fixtures. Execute selected pure AST nodes only, never bot modules."""
import ast
import __future__
import html
import json
import math
import re
import types
from pathlib import Path
from build_phase1_reference import ROOT, show

class Button(dict):
    def __init__(self, text, **kwargs): super().__init__(text=text, **kwargs)
    def __getattr__(self, key): return self.get(key)
class Markup(dict):
    def __init__(self, rows): super().__init__(inline_keyboard=rows)

def selected(path, names, functions):
    tree=ast.parse(show(path))
    nodes=[]
    for n in tree.body:
        name=n.name if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) else n.target.id if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) else n.targets[0].id if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) else ''
        if name in names or name in functions: nodes.append(n)
    env={'re':re,'html':html,'math':math,'InlineKeyboardButton':Button,'InlineKeyboardMarkup':Markup}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),path,'exec',flags=__future__.annotations.compiler_flag),env)
    return env

def build():
    h=selected('app/services/help_center_pro.py',['MEMBER_PAGES','ADMIN_PAGES','OWNER_PAGES','OTHERS_PAGES','_AZ_PER_PAGE'],['_all_commands_for_role','_total_live_command_count','build_help_home_view','build_category_view','build_az_index_view'])
    views=[]
    for owner in [False,True]:
        text,kb=h['build_help_home_view'](owner);views.append({'kind':'home','owner':owner,'text':text,'reply_markup':kb})
        for category in ['members','admin','owner','others','unknown']:
            pages=h.get(category.upper()+'_PAGES',h['MEMBER_PAGES'])
            for page in range(-1,len(pages)+1):
                text,kb=h['build_category_view'](category,page,owner);views.append({'kind':'category','category':category,'page':page,'owner':owner,'text':text,'reply_markup':kb})
        for page in range(-1,math.ceil(len(h['_all_commands_for_role'](owner))/h['_AZ_PER_PAGE'])+1):
            text,kb=h['build_az_index_view'](page,owner);views.append({'kind':'az','page':page,'owner':owner,'text':text,'reply_markup':kb})
    src=ast.parse(show('app/services/premium_ui_engine_v102.py'))
    regex_names=[]
    for n in src.body:
        if isinstance(n,(ast.Assign,ast.AnnAssign)) and ((110 <= n.lineno < 396) or (440<=n.lineno<470)):
            regex_names.append(n.target.id if isinstance(n,ast.AnnAssign) else n.targets[0].id)
    p=selected('app/services/premium_ui_engine_v102.py',regex_names,['classify_button_style','pick_smart_button_emoji','decorate_button_text_with_emoji','is_html_balanced','_strip_tags','_polish_header_emoji','_should_be_expandable','_find_header_split_idx','format_premium_quote_text'])
    buttons=[]
    for v in views:
        buttons.extend(b for row in v['reply_markup']['inline_keyboard'] for b in row)
    for text in ['Add to Group','Help & Commands','Contact Owner','📘 Help & Commands','👑 Contact Owner','1/20','A','1','मदद','Mute','Back','Save','Open App','Generic','Admin OFF','Admin ON','🧑🏽‍💻 Test','🇮🇳 Test','• Menu','99%', '👨‍👩‍👦'*21]:
        for cb in ['test','pui:open','ltr:tog:123','noop']:
            buttons.append({'text':text,'callback_data':cb})
    cases=[]
    for button in {json.dumps(b,sort_keys=True):b for b in buttons}.values():
        style=p['classify_button_style'](Button(**button));decorated=p['decorate_button_text_with_emoji'](button['text'],style=style,is_url=bool(button.get('url')),is_webapp=bool(button.get('web_app')))
        cases.append({'button':button,'style':style,'decorated':decorated})
    quotes=[]
    texts=['short','https://example.com',* [v['text'] for v in views[:6]],'<b>Settings</b>\n━━━━━━━━━━\n'+ '\n'.join('Long body line '+str(i) for i in range(25)), 'Study Header\n\n'+'a'*75+'\nAnother line','<b>Broken\n\n'+'a'*100]
    for text in texts:
        for mode in [None,'HTML','Markdown']:
            for caption in [False,True]:
                result,pm=p['format_premium_quote_text'](text,mode,is_caption=caption)
                quotes.append({'text':text,'mode':mode,'caption':caption,'result':result,'parseMode':pm})
    out=ROOT/'tests/fixtures/phase2-ui.json';out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({'help':views,'buttons':cases,'quotes':quotes},ensure_ascii=False,indent=2)+'\n')
    print(f'{len(views)} help views, {len(cases)} buttons, {len(quotes)} quote cases')
if __name__=='__main__':build()
