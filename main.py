import os
import re
import logging
import shutil
import datetime
import json, yaml
import mistune
import frontmatter
from urllib.parse import quote, unquote
from typing import Any

BASE_PATH = os.path.dirname(__file__)
templates = {}
entrance = False
ALLOW_CONFIG_EX = {
    'json': {
        'stream': json.load,
        'text': json.loads,
    },
    'yaml': {
        'stream': yaml.safe_load,
        'text': yaml.safe_load,
    },
    'yml': {
        'stream': yaml.safe_load,
        'text': yaml.safe_load,
    },
}

create_markdown = lambda: mistune.create_markdown(renderer='ast', plugins=['table','strikethrough'])

def escape_xaml(text, attr: dict = {}):
    if text is None:
        return ''
    b = text.replace('&', '&amp;')\
    .replace('<', '&lt;')\
    .replace('>', '&gt;')\
    .replace('"', '&quot;')\
    .replace("'", '&apos;')\
    .replace("{", '&#x7B;')\
    .replace("}", '&#x7D;')\

    for o, n in attr.items():
        b = b.replace(o, n)

    return b

def load_all_template():
    global templates
    logging.info('开始加载模板')
    templates = {}
    templates_path = os.path.join(BASE_PATH, 'templates')
    for root, dirs, files in os.walk(templates_path):
        for file in files:
            file_path = os.path.join(root, file)
            name = os.path.relpath(file_path, templates_path)
            if name.endswith('.xaml'):
                name = name[:-len('.xaml')]
            name = name.replace('\\', '/')
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    templates[name] = f.read()
            except Exception as e:
                logging.error(f'加载模板失败: {file_path}, 错误: {e}')
                exit()
    logging.info(f'已加载 {len(templates)} 个模板')

def replaces(string: str, s: dict):
    output = string
    for l, d in s.items():
        output = output.replace('{'+l+'}', str(d))
    return output

def load_config():
    global OUTPUT_URL, NAME
    logging.info('开始加载配置')
    config_path = os.path.join(BASE_PATH, 'config.json')
    try:
        if os.path.exists(config_path):
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            assert 'name' in config, '无 name 字段'
            assert 'output_url' in config, '无 url 字段'
        else:
            config = {
                'name': 'PCLCustomHelpBuilder',
                'output_url': '',
            }
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False)
    except BaseException as e:
        logging.error(f'加载配置失败: {e}')
        exit()
    NAME = config['name']
    OUTPUT_URL = config['output_url']

def load_contents():
    global base_catalogue, doc_tags
    logging.info('开始加载文件布局')
    doc_tags = {}
    base_catalogue = []
    def load_path(path='', docpath=''):
        global doc_tags
        output = []
        contents_path = os.path.join(BASE_PATH, 'docs', path)
        items = sorted(os.listdir(contents_path), key=lambda f: os.path.isfile(os.path.join(contents_path, f)))
        for item in items:
            if item.startswith('.'):
                continue
            format_item = item.replace(' ', '_')
            item_path = os.path.join(contents_path, item)
            if os.path.isfile(item_path) and item.endswith('.md'):
                if os.path.exists(os.path.join(contents_path, item[:-3])) or item == '_index.md':
                    continue
                post = frontmatter.load(item_path)
                output.append({
                    'name': post.get('title', format_item[:-3]),
                    'file': path+item,
                    'visiable': post.get('visiable', True),
                    'entrance': post.get('entrance', False),
                    'tags': post.get('tags', []),
                    'index': post.get('index', 0),
                    'image': post.get('image', None)
                })
                if not isinstance(post.get('visiable', True), bool):
                    logging.error(f'Visiable错误: {path+item}: {post.get('visiable', True)}')
                    exit()
                if not isinstance(post.get('entrance', False), bool):
                    logging.error(f'Entrance错误: {path+item}: {post.get('entrance', True)}')
                    exit()
                if not isinstance(post.get('tags', []), list):
                    logging.error(f'Tags列表错误: {path+item}: {post.get('tags', [])}')
                    exit()
                if not isinstance(post.get('index', 0), int):
                    logging.error(f'Index错误: {path+item}: {post.get('index', 0)}')
                    exit()
                for t in post.get('tags', []): # type: ignore
                    if t not in doc_tags:
                        doc_tags[t] = []
                    doc_tags[t].append(docpath+post.get('title', format_item[:-3])) # type: ignore
            elif os.path.isdir(item_path):
                dir_config = {}
                for allowex, func in ALLOW_CONFIG_EX.items():
                    if os.path.exists(os.path.join(item_path, f'_config.{allowex}')):
                        with open(os.path.join(item_path, f'_config.{allowex}'), 'r', encoding='utf-8') as f:
                            dir_config = func['stream'](f)
                            break
                if os.path.exists(os.path.join(contents_path, f'{item}', '_index.md')):
                    index_file = os.path.join(contents_path, f'{item}', '_index.md')
                elif os.path.exists(os.path.join(contents_path, f'{item}.md')):
                    index_file = os.path.join(contents_path, f'{item}.md')
                else:
                    index_file = None
                if index_file:
                    index_post_config = frontmatter.load(index_file).metadata
                else:
                    index_post_config = {}
                output.append({
                    'name': (dirname := str(dir_config.get('name', format_item))),
                    'file': index_file if index_file else False,
                    'category': (category := dir_config.get('category', False)),
                    'folded': dir_config.get('folded', False) and not category,
                    'visiable': dir_config.get('visiable', True) or category,
                    'sub': load_path(path+item+'/', docpath+dirname+'/'),
                    'index': dir_config.get('index', 0),
                    'tiering': dir_config.get('tiering', False) and not category,
                    'tags': index_post_config.get('tags', []) if not category else [],
                    'docpath': docpath,
                    'image': index_post_config.get('image', None)
                })
                if not isinstance(dir_config.get('visiable', True), bool):
                    logging.error(f'Visiable错误: {path+item}: {dir_config.get('visiable', True)}')
                    exit()
                if not isinstance(dir_config.get('index', dir_config.get('index', 0)), int):
                    logging.error(f'Index错误: {path+item}: {dir_config.get('index', dir_config.get('index', 0))}')
                    exit()
            elif os.path.isfile(item_path) and any([item.endswith(f'.docjump.{allowex}') for allowex in ALLOW_CONFIG_EX.keys()]):
                docjump_config = {}
                for allowex, func in ALLOW_CONFIG_EX.items():
                    if item.endswith(f'.docjump.{allowex}'):
                        with open(item_path, 'r', encoding='utf-8') as f:
                            if item.endswith(f'.docjump.{allowex}'):
                                docjump_config = func['stream'](f) or {}
                                break
                match docjump_config.get('type', ''):
                    case 'doc':
                        output.append({
                            'docjump_name': docjump_config.get('name', item[:-13]),
                            'docjump_type': '打开帮助',
                            'docjump_data': OUTPUT_URL+docjump_config.get('data', ''),
                            'isdoc': False,
                            'notdoctype': 'docjump',
                            'index': docjump_config.get('index', 0),
                        })
                    case 'web':
                        output.append({
                            'docjump_name': docjump_config.get('name', item[:-13]),
                            'docjump_type': '打开网页',
                            'docjump_data': docjump_config.get('data', ''),
                            'isdoc': False,
                            'notdoctype': 'docjump',
                            'index': docjump_config.get('index', 0),
                        })
                    case _:
                        output.append({
                            'docjump_name': docjump_config.get('name', item[:-13]),
                            'docjump_type': docjump_config.get('type', ''),
                            'docjump_data': docjump_config.get('data', ''),
                            'isdoc': False,
                            'notdoctype': 'docjump',
                            'index': docjump_config.get('index', 0),
                        })
        return output
    def load_config():
        global docconfig
        docconfig = {}
        if os.path.isfile(os.path.join(BASE_PATH, 'docs', '.config', 'footer.md')):
            logging.info('找到页脚文件')
            with open(os.path.join(BASE_PATH, 'docs', '.config', 'footer.md'), 'r', encoding='utf-8') as f:
                docconfig['footer'] = f.read()
    def load_doctemplate():
        global doc_templates
        doc_templates = {}
        if os.path.isdir(os.path.join(BASE_PATH, 'docs', '.template')):
            doc_templates_path = os.path.join(BASE_PATH, 'docs', '.template')
            for root, dirs, files in os.walk(doc_templates_path):
                for file in files:
                    if not file.endswith('.md'):
                        continue
                    file_path = os.path.join(root, file)
                    xd_path = os.path.join(os.path.relpath(root, doc_templates_path), file)
                    if xd_path.startswith('.'):
                        xd_path = xd_path[1:]
                    else:
                        xd_path = '/'+xd_path
                    xd_path = xd_path.replace('\\', '/')
                    with open(file_path, 'r', encoding='utf-8') as f:
                        doc_templates[xd_path] = f.read()
    try:    
        base_catalogue = load_path()
    except Exception as e:
        logging.error(f'加载 contents 时发生错误: {e}')
        exit()
    try:    
        load_config()
    except Exception as e:
        logging.error(f'加载 config 时发生错误: {e}')
        exit()
    try:    
        load_doctemplate()
    except Exception as e:
        logging.error(f'加载 doc template 时发生错误: {e}')
        exit()

def build_docs():
    logging.info('开始生成输出文件')
    shutil.rmtree(os.path.join(BASE_PATH, 'output'), ignore_errors=True)
    os.makedirs(os.path.join(BASE_PATH, 'output'), exist_ok=True)
    markdown = create_markdown()

    def replace_doc_template(raw: str):
        data = raw.splitlines()
        if len(data) == 0:
            return ''
        tpl_name = data[0]
        tpl_doc_name = '/'+tpl_name+'.md'
        if tpl_doc_name not in doc_templates:
            return ''

        p = {}
        for parameter in data[1:]:
            if '=' not in parameter:
                continue
            k, v = parameter.split('=', maxsplit=1)
            p[k] = v

        tpl_token = markdown(doc_templates[tpl_doc_name])
        return analysis_level(tpl_token, doc_template=True, doc_template_p=p)
    def analysis_para(para_data, **attr):
        def data_to_text(link_data):
            raw = ''
            for c in link_data:
                if 'raw' in c:
                    raw += c['raw']
                elif 'children' in c:
                    raw += data_to_text(c['children'])
            return raw
        para = ''
        for tokenindex, token in enumerate(para_data, start=1):
            match token['type']:
                case 'linebreak':
                    t = f'body/para/lb'
                    para += templates[t]
                case 'text':
                    if 'textattr' in attr:
                        style = ''
                        t = f'body/para/text/style_text'
                        if 'blod' in attr['textattr']:
                            style += templates[f'body/para/text/bold']
                        if 'italic' in attr['textattr']:
                            style += templates[f'body/para/text/italic']
                        if 'strikethrough' in attr['textattr']:
                            style += templates[f'body/para/text/strikethrough']
                        para += replaces(templates[t],{
                            'content': token['raw'],
                            'style': style
                        })
                    else:
                        para += escape_xaml(token['raw'])
                case 'inline_html':
                    para += escape_xaml(token['raw'])
                case 'strong':
                    para += analysis_para(token['children'], 
                    **{**attr, 'textattr': attr.get('textattr', [])+
                       ['blod']})
                case 'emphasis':
                    para += analysis_para(token['children'], 
                    **{**attr, 'textattr': attr.get('textattr', [])+
                       ['italic']})
                case 'strikethrough':
                    para += analysis_para(token['children'], 
                    **{**attr, 'textattr': attr.get('textattr', [])+
                       ['strikethrough']})
                case 'codespan':
                    t = f'body/para/inlinecode'
                    para += replaces(templates[t],{
                        'content':escape_xaml(token['raw'][0])+escape_xaml(token['raw'][1:])
                    })
                case 'link':
                    url = unquote(token['attrs']['url'])
                    # 网址链接
                    if url.startswith('http://') or url.startswith('https://'):
                        t = f'body/para/event_btn'
                        url = ['打开网页', url]
                    # 自定义功能按钮
                    elif url.startswith('event!'):
                        t = f'body/para/event_btn'
                        url = url[6:].split('!', maxsplit=1)
                    # 本帮助内跳转
                    elif url.startswith('jump!'):
                        t = f'body/para/event_btn'
                        url = ['打开帮助', OUTPUT_URL+url[5:]+'.json']
                    elif url.startswith('/'):
                        t = f'body/para/event_btn'
                        url = ['打开帮助', OUTPUT_URL+url[1:]+'.json']
                    # 黑幕
                    elif url.startswith('hidden!'):
                        t = f'body/para/hidden'
                        para += replaces(templates[t],{
                            'content': analysis_para(token['children'], **attr)
                        })
                        continue
                    # 文档模板参数占位符
                    elif url.startswith('doctemplate!') and attr.get('doc_template', False):
                        url = url[5:].split('!')
                        ok = False
                        for k in url[:-1]:
                            if k in attr.get('doc_template_p', {}):
                                para += escape_xaml(attr.get('doc_template_p', {})[k])
                                ok = True
                                break
                        if not ok:
                            para += escape_xaml(url[-1])
                        continue
                    # 复制文本
                    else:
                        t = f'body/para/event_btn'
                        url = ['复制文本', url]
                    para += replaces(templates[t],{
                        'type':url[0],
                        'data':escape_xaml(url[1]),
                        'content': analysis_para(token['children'], **attr)
                    })
                case 'image':
                    t = f'body/para/image'
                    url = token['attrs']['url']
                    if url.startswith('/'):
                        url = os.path.join(OUTPUT_URL, '.public', url[1:]).replace('\\', '/')
                    para += replaces(templates[t],{
                        'image':url,
                        'title': data_to_text(token['children'])
                    })
        return para
    def analysis_level(level_tokens, **attr):
        body = ''
        for tokenindex, token in enumerate(level_tokens, start=1):
            match token['type']:
                case 'heading':
                    t = f'body/h{token['attrs']['level']}'
                    body += replaces(templates[t],{
                        'content':analysis_para(token['children'], **attr)
                    })
                case 'paragraph':
                    t = f'body/para'
                    body += replaces(templates[t],{
                        'content':analysis_para(token['children'], **attr)
                    })
                case 'block_text':
                    t = f'body/para'
                    body += replaces(templates[t],{
                        'content':analysis_para(token['children'], **attr)
                    })
                case 'block_quote':
                    if len(token['children'][0].get('children', [])) > 0:
                        if token['children'][0]['children'][0].get('raw', '') == '[warn]':
                            token['children'][0]['children'].pop(0)
                            t = f'body/quote/warn'
                        elif token['children'][0]['children'][0].get('raw', '') == '[tip]':
                            token['children'][0]['children'].pop(0)
                            t = f'body/quote/tip'
                        elif len(customcolor := re.findall(r"\[#([0-9a-fA-F]{6})\]", token['children'][0]['children'][0].get('raw', ''))) > 0:
                            token['children'][0]['children'].pop(0)
                            t = f'body/quote/custom'
                        else:
                            t = f'body/quote/main'
                    else:
                        t = f'body/quote/main'
                    body += replaces(templates[t],{
                        'content':analysis_level(token['children'], **attr)
                    })  if not t == f'body/quote/custom' else replaces(templates[t],{
                        'content':analysis_level(token['children'], **attr),\
                        'color': customcolor[0] # type: ignore
                    })
                case 'list':
                    if token['attrs']['ordered']:
                        t = f'body/list/number_list'
                    else:
                        t = f'body/list'
                    body += replaces(templates[t],{
                        'items':analysis_level(token['children'], **attr)
                    })
                case 'list_item':
                    t = 'body/list/item'
                    body += replaces(templates[t],{
                        'content':analysis_level(token['children'], **attr)
                    })
                case 'block_code':
                    def block_code_replace_placeholder(data):
                        if data.startswith('doctemplate!') and attr.get('doc_template', False):
                            data = data[5:].split('!')
                            if len(data) == 2:
                                if data[1] in attr.get('doc_template_p', {}):
                                    return escape_xaml(attr.get('doc_template_p', {})[data[1]])
                                else:
                                    return ''
                            for k in data[1:-1]:
                                if k in attr.get('doc_template_p', {}):
                                    return escape_xaml(attr.get('doc_template_p', {})[k])
                            return escape_xaml(data[-1])
                        else:
                            return ''
                    h_lang = 'info' in token.get('attrs',{})
                    token['raw'] = re.sub(
                        r'\{\{([^}]+)\}\}', 
                        lambda m: block_code_replace_placeholder(m.group(1)),
                        token['raw']
                    )
                    if h_lang:
                        if token['attrs']['info'] == 'xaml' and token['raw'].startswith('<!-- pcl -->'):
                            t = f'body/source_code'
                            body += replaces(templates[t],{
                                'content':token['raw']
                            })
                            continue
                        if token['attrs']['info'] == 'template':
                            body += replace_doc_template(token['raw'])
                            continue
                        t = f'body/codeblock_lang'
                    else:
                        t = f'body/codeblock'

                    para_content = []
                    l = len(token['raw'].splitlines())
                    for index, line in enumerate(token['raw'].splitlines(), start=1):
                        para_content.append({
                            'raw': line,
                            'type': 'text'
                        })
                        if index != l:
                            para_content.append({'type': 'linebreak'})

                    if h_lang:
                        body += replaces(templates[t],{
                            'lang':token['attrs']['info'],
                            'code':escape_xaml(token['raw'], {'\n':'&#xA;'}),
                            'content':analysis_para(para_content, **attr)
                        })
                    else:
                        body += replaces(templates[t],{
                            'code':escape_xaml(token['raw'], {'\n':'&#xA;'}),
                            'content':analysis_para(para_content, **attr)
                        })
                case 'thematic_break':
                    t = f'body/hr'
                    body += templates[t]
                case 'block_html':
                    t = f'body/para'
                    body += replaces(templates[t],{
                        'content':analysis_para([{
                            'raw': token['raw'],
                            'type': 'text'
                        }], **attr)
                    })
                case 'table':
                    t = [
                        f'body/table',
                        f'body/table/definitions/column',
                        f'body/table/definitions/row',
                    ]

                    t_head = {}
                    t_body = {}
                    for c in token['children']:
                        if c['type'] == 'table_head':
                            t_head = c
                        if c['type'] == 'table_body':
                            t_body = c

                    body += replaces(templates[t[0]],{
                        'head-definitions':' '.join([templates[t[1]]] * len(t_head['children'])),
                        'head-items':analysis_level(t_head['children'], table_type='head', **attr),
                        'body-row-definitions':' '.join([templates[t[2]]] * len(t_body['children'])),
                        'body-column-definitions':' '.join([templates[t[1]]] * len(t_head['children'])),
                        'body-items':' '.join([
                            analysis_level(row['children'], table_type='body', table_bottom=(rowindex==len(t_body['children'])), table_row=rowindex-1, **attr)
                            for rowindex, row in enumerate(t_body['children'], start=1)
                        ]),
                    })
                case 'table_cell':
                    if attr.get('table_type') == 'head':
                        if tokenindex == 1:
                            t = f'body/table/head/left'
                        elif tokenindex == len(level_tokens):
                            t = f'body/table/head/right'
                        else:
                            t = f'body/table/head/middle'
                        body += replaces(templates[t],{
                            'column-index':tokenindex-1,
                            'content':analysis_para(token['children'], **attr)
                        })
                    elif attr.get('table_type') == 'body':
                        if attr.get('table_bottom'):
                            if tokenindex == 1:
                                t = f'body/table/body/left'
                            elif tokenindex == len(level_tokens):
                                t = f'body/table/body/right'
                            else:
                                t = f'body/table/body/bottom'
                        else:
                            if tokenindex == 1:
                                t = f'body/table/body/middleleft'
                            elif tokenindex == len(level_tokens):
                                t = f'body/table/body/middleright'
                            else:
                                t = f'body/table/body/middle'
                        body += replaces(templates[t],{
                            'column-index':tokenindex-1,
                            'row-index':attr.get('table_row'),
                            'content':analysis_para(token['children'], **attr)
                        })
        return body
    
    def catalogue_xaml(doc_name, hold_name, path='', indent: int|float =0, cdata=base_catalogue, tiering=False, tiering_pname='', un_tiering_pname=None):
        output = ''
        sorted_content = sorted(cdata, key=
            lambda x: ((1 if x.get('sub') else 0), (1 if x.get('category') else 0), x.get('index', 0))
        )
        if tiering:
            sorted_content.insert(0, {
                'return': True
            })
        for c in sorted_content:
            if c.get('return'):
                output += replaces(templates['sidebar/item_return'],{
                    'indent': indent * 20,
                    'name': '返回',
                    'url': OUTPUT_URL+path+tiering_pname+'-surfacelayer.json',
                })
            elif not c.get('isdoc', True):
                match c.get('notdoctype'):
                    case 'docjump':
                        output += replaces(templates['sidebar/item_jump'],{
                            'indent': indent * 20,
                            'name': c.get('docjump_name'),
                            'type': c.get('docjump_type'),
                            'data': c.get('docjump_data'),
                        })
            elif c.get('visiable') or path in hold_name:
                if c.get('category'):
                    output += replaces(templates['sidebar/item_category'],{
                        'indent': indent * 20,
                        'name': c['name'],
                        'url': OUTPUT_URL+path+c['name']+'.json',
                    })
                else:
                    if path+c['name'] == un_tiering_pname:
                        output += replaces(templates['sidebar/item_hold_enter'],{
                            'indent': indent * 20,
                            'name': c['name'],
                            'url': OUTPUT_URL+path+c['name']+'.json',
                        })
                        continue
                    if path+c['name'] == hold_name:
                        output += replaces(templates['sidebar/item_hold'],{
                            'indent': indent * 20,
                            'name': c['name'],
                        })
                    else:
                        if not ((c.get('folded') or c.get('tiering')) and not (hold_name.startswith(path+c['name']+'/') or hold_name == path+c['name'])):
                            output += replaces(templates['sidebar/item'],{
                                'indent': indent * 20,
                                'name': c['name'],
                                'url': OUTPUT_URL+path+c['name']+'.json',
                            })
                        else:
                            if c.get('tiering'):
                                output += replaces(templates['sidebar/item_enter'],{
                                    'indent': indent * 20,
                                    'name': c['name'],
                                    'url': OUTPUT_URL+path+c['name']+'.json',
                                })
                            else:
                                output += replaces(templates['sidebar/item_more'],{
                                    'indent': indent * 20,
                                    'name': c['name'],
                                    'url': OUTPUT_URL+path+c['name']+'.json',
                                })
                if c.get('sub',[]):
                    if not ((c.get('folded') or c.get('tiering')) and not (hold_name.startswith(path+c['name']+'/') or (path+c['name'] == hold_name))):
                        output += catalogue_xaml(doc_name, hold_name, path+c['name']+'/', indent+(0.3 if c.get('category') else 1), c['sub'], un_tiering_pname=un_tiering_pname)
                    if c.get('category'):
                        output += templates['sidebar/item_category_bottom']
                        
        return output
    def tags_xaml(hold = None, up = [], tag_page=False):
        output = ''
        for t in list(doc_tags.keys()):
            if hold == t:
                output += replaces(templates['sidebar/item_hold'],{
                    'indent': 0,
                    'name': t+': '+str(len(doc_tags[t])),
                })
            else:
                if t in up:
                    output += replaces(templates['sidebar/item_tag'],{
                        'indent': 0,
                        'name': t+': '+str(len(doc_tags[t])),
                        'url': OUTPUT_URL+'.tags/'+t+'.json'
                    })
                else:
                    output += replaces(templates['sidebar/item'],{
                        'indent': 0,
                        'name': t+': '+str(len(doc_tags[t])),
                        'url': OUTPUT_URL+'.tags/'+t+'.json'
                    })
        return replaces(templates['sidebar/tag'],{
            'tags': output
        }) if not tag_page else output
    def footer_xaml(post = {}):
        if 'footer' in docconfig:
            return analysis_level(markdown(docconfig['footer']), footer=True, footerdata=post)
        else:
            return None

    def analysis_contents(catalogue=base_catalogue, namepath='', tiering_data=None):
        global entrance
        # 层级下生成文件
        occupied_name = []

        if tiering_data == None:
            tiering_data = []
        tiering_level = False
        for content in sorted(catalogue if namepath != '' else catalogue + [{
            'name': NAME+' 目录', 
            'file': False, 
            'mainpage': True, 
            'sub': base_catalogue
        }], key=lambda x: int(x.get('index', 0))):
            if content.get('mainpage') and entrance:
                continue
            if not content.get('isdoc', True):
                continue
            doc_name = content['name']
            
            if doc_name in occupied_name:
                logging.error(f'contents 文档名重复: {doc_name}')
                exit()
            if doc_name == 'Custom':
                logging.error(f'contents 禁止使用的文档名: {doc_name}')
                exit()
            logging.info(f'生成文件: {namepath}{doc_name}')
            occupied_name.append(doc_name)

            # 头部
            header = ''
            if content.get('image'):
                header += replaces(templates['body/header/image'], {
                    'url': os.path.join(OUTPUT_URL, '.public', content.get('image'))
                })

            if content['file'] != False:
                if 'file' not in content:
                    logging.error(f'contents 未引用文档: {content}')
                    exit()
                doc_file_path = os.path.join(BASE_PATH, 'docs', content['file'])
                if not os.path.exists(doc_file_path):
                    logging.error(f'contents 未知引用文档: {content['file']}')
                    exit()

                with open(doc_file_path,'r',encoding='utf-8') as f:
                    raw_data = frontmatter.load(f).content
            else:
                def subdoc(*a, **kwa):
                    def _(docdata, path=''):
                        sdoutput = []
                        for sd in sorted(docdata.get('sub',[]), key=lambda x: ((1 if x.get('sub') else 0), (1 if x.get('category') else 0), x['index'])):
                            if sd['visiable']:
                                sdoutput.append(f'- [{sd['name']}](jump!{quote(namepath+(doc_name+'/' if not content.get('mainpage') else '')+path+sd['name'])})')
                                if 'sub' in sd:
                                    sdoutput.append(_(sd, path+sd['name']+'/'))
                        return sdoutput
                    def join_with_indent(items, depth=0) :
                        lines = []
                        for item in items:
                            if isinstance(item, str):
                                lines.append(" " * (depth * 2) + item)
                            elif isinstance(item, list):
                                lines.append(join_with_indent(item, depth + 1))
                        return "\n".join(lines)
                    sdoutput = join_with_indent(_(*a, **kwa))
                    return sdoutput

                raw_data = '\n'.join((
                    f'# {doc_name}',
                    f'',
                    subdoc(content)
                ))
            
            body = analysis_level(markdown(raw_data))

            # 页脚
            footer = footer_xaml(content.get('post', {}))

            # 目录
            if content.get('tiering'):
                tiering_data.append({
                    'pname': content['name'],
                    'data': content
                })
                tiering_level = True
            in_tiering = len(tiering_data) > 0
            page_catalogue = catalogue_xaml(
                doc_name if not content.get('mainpage') else '',
                namepath+(doc_name if not content.get('mainpage') else ''), 
                tiering=in_tiering,
                cdata=[tiering_data[-1]['data']] if in_tiering else base_catalogue,
                path=tiering_data[-1]['data'].get('docpath') if in_tiering else '',
                tiering_pname=tiering_data[-1]['pname']  if in_tiering else '',
            )

            # 标签
            if doc_tags:
                tags = tags_xaml(up=content.get('tags', []))
            else:
                tags = ''

            page = replaces(templates['page'],{
                'page_resources': templates['page_resources'],
                'catalogue': replaces(templates['sidebar/catalogue'],{
                    'catalogue': page_catalogue
                }),
                'tag':tags,
                'header': header,
                'body':body,
                'name':NAME,
                'footer':footer if footer else '',
                'vfooter':'Visible' if footer else 'Collapsed'
            })

            if not content.get('mainpage'):
                os.makedirs(os.path.join(BASE_PATH, 'output', namepath), exist_ok=True)
                with open(os.path.join(BASE_PATH, 'output', namepath+doc_name+'.xaml'), 'w', encoding='utf-8') as f:
                    f.write(page)
                with open(os.path.join(BASE_PATH, 'output', namepath+doc_name+'.json'), 'w', encoding='utf-8') as f:
                    f.write(json.dumps({'Title':f'{NAME} | {doc_name}'}, ensure_ascii=False))
            
            if content.get('entrance') or (content.get('mainpage') and not entrance):
                if content.get('tiering'):
                    logging.error(f'入口禁止设置嵌套目录: {content['file']}')
                    exit()
                if entrance:
                    logging.error(f'contents 多个入口: {content['file']}')
                    exit()
                entrance = True
                with open(os.path.join(BASE_PATH, 'output', 'Custom.xaml'), 'w', encoding='utf-8') as f:
                    f.write(page)
                with open(os.path.join(BASE_PATH, 'output', 'Custom.json'), 'w', encoding='utf-8') as f:
                    f.write(json.dumps({'Title':f'{NAME} | {doc_name}'}, ensure_ascii=False))

            if content.get('tiering'):
                un_tiering_catalogue_page = replaces(templates['page'],{
                    'page_resources': templates['page_resources'],
                    'catalogue': replaces(templates['sidebar/catalogue'],{
                        'catalogue': catalogue_xaml(
                        doc_name if not content.get('mainpage') else '',
                        namepath+(doc_name if not content.get('mainpage') else ''), 
                        tiering=len(tiering_data) != 1,
                        cdata=[tiering_data[-2]['data']] if len(tiering_data) != 1 else base_catalogue,
                        path=tiering_data[-2]['data'].get('docpath') if len(tiering_data) != 1 else '',
                        tiering_pname=tiering_data[-2]['pname'] if len(tiering_data) != 1 else '',
                        un_tiering_pname=content.get('docpath')+content.get('name')
                    )
                    }),
                    'tag':tags,
                    'header': header,
                    'body':body,
                    'name':NAME,
                    'footer':footer if footer else '',
                    'vfooter':'Visible' if footer else 'Collapsed'
                })
                with open(os.path.join(BASE_PATH, 'output', namepath+doc_name+'-surfacelayer.xaml'), 'w', encoding='utf-8') as f:
                    f.write(un_tiering_catalogue_page)
                with open(os.path.join(BASE_PATH, 'output', namepath+doc_name+'-surfacelayer.json'), 'w', encoding='utf-8') as f:
                    f.write(json.dumps({'Title':f'{NAME} | {doc_name}'}, ensure_ascii=False))

            if content.get('sub',[]) and not content.get('mainpage'):
                analysis_contents(content['sub'], namepath+doc_name+'/', tiering_data=tiering_data)
            if tiering_level:
                tiering_data.pop()
                tiering_level = False
    def analysis_tags():
        for t in list(doc_tags.keys()):
            os.makedirs(os.path.join(BASE_PATH, 'output', '.tags'), exist_ok=True)
            raw_data = '\n'.join((
                f'# 标签 {t}',
                f'',
                *[
                    f'- [{tdoc}](jump!{tdoc})'
                    for tdoc in doc_tags[t]
                ]
            ))
            body = analysis_level(markdown(raw_data))
            tags = tags_xaml(hold=t)
            footer = footer_xaml()

            page = replaces(templates['page'],{
                'page_resources': templates['page_resources'],
                'catalogue': '',
                'tag':tags,
                'body':body,
                'name':NAME,
                'footer':footer if footer else '',
                'vfooter':'Visible' if footer else 'Collapsed'
            })
            os.makedirs(os.path.join(BASE_PATH, 'output', '.tags'), exist_ok=True)
            with open(os.path.join(BASE_PATH, 'output', '.tags', f'{t}.xaml'), 'w', encoding='utf-8') as f:
                f.write(page)
            with open(os.path.join(BASE_PATH, 'output', '.tags', f'{t}.json'), 'w', encoding='utf-8') as f:
                f.write(json.dumps({'Title':f'{NAME} | 标签 {t}'}, ensure_ascii=False))
    def copy_public_file():
        logging.info('开始复制public文件')
        shutil.copytree(os.path.join(BASE_PATH, 'public'), os.path.join(BASE_PATH, 'output/.public'), dirs_exist_ok=True)

    analysis_contents()
    analysis_tags()
    copy_public_file()

LOG_FORMAT = '[%(asctime)s %(levelname)s] - %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'

def setup_logging():
    shutil.rmtree(os.path.join(BASE_PATH, 'log'), ignore_errors=True)
    os.makedirs(os.path.join(BASE_PATH, 'log'), exist_ok=True)
    log_filename = os.path.join(BASE_PATH, 'log', f'log_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.log')

    # 根 logger 配置
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

    # 文件 handler
    file_handler = logging.FileHandler(log_filename, encoding='utf-8')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # 控制台 handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    logging.info(f'日志文件: {log_filename}')

def main():
    logging.info('主程序开始')
    os.makedirs(os.path.join(BASE_PATH, 'public'), exist_ok=True)
    os.makedirs(os.path.join(BASE_PATH, 'output'), exist_ok=True)
    load_config()
    load_all_template()
    load_contents()
    build_docs()

if __name__ == '__main__':
    setup_logging()
    main()