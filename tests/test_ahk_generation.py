import ast
from pathlib import Path
import re
from types import SimpleNamespace
from typing import Any
import unittest

import warnings
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]


def load_functions(
    path: str,
    names: set[str],
    namespace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    source = ROOT / path
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SyntaxWarning)
        tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
    nodes = [node for node in tree.body if (
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names
    ) or (
        isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in {
                'TAB_SPACE', 'FUNC_DICT', 'func_dict_key_set',
            } for target in node.targets
        )
    )]
    found = {node.name for node in nodes if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if found != names:
        raise AssertionError(f'Missing production functions: {names - found}')
    if namespace is None:
        namespace = {}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), namespace)
    return namespace


# Only the XML selectors used by the syntax generator are needed here.
class XmlNode:
    def __init__(
        self,
        element: ElementTree.Element | None = None,
        parent: 'XmlNode | None' = None,
    ) -> None:
        self.element = element if element is not None else ElementTree.Element('div')
        self.parent = parent
        self.nodes = parent.nodes if parent is not None else {}
        self.nodes[id(self.element)] = self
        self.children = [XmlNode(child, self) for child in self.element]

    @property
    def attrs(self) -> dict[str, str]:
        return self.element.attrib

    @property
    def text(self) -> str:
        return ''.join(self.element.itertext())

    @property
    def innerHTML(self) -> str:
        return ''.join(ElementTree.tostring(child, encoding='unicode') for child in self.element)

    @innerHTML.setter
    def innerHTML(self, value: str) -> None:
        self.__init__(ElementTree.fromstring(f'<div>{value}</div>'))

    def select(self, selector: str) -> list['XmlNode']:
        xpath = re.sub(r'\[([a-z_]+)=', r'[@\1=', selector.replace('>', '/'))
        return [self.nodes[id(element)] for element in self.element.findall(f'.//{xpath}')]

    def select_one(self, selector: str) -> 'XmlNode | None':
        elements = self.select(selector)
        return elements[0] if elements else None

    def remove(self) -> None:
        if self.parent is not None:
            self.parent.element.remove(self.element)


def compile_xml(xml: str) -> str:
    namespace = load_functions('templates/ahkblockly.py', {
        'FindCurrent', 'XmlToAHK', 'ToFullWidthString', 'Comment',
        'AHK_value', 'AHK_statement', 'AHK_block',
    })
    output = SimpleNamespace(text='')
    namespace.update(DIV=XmlNode, doc={'textarea_ahk': output})
    namespace['XmlToAHK'](SimpleNamespace(
        type='input', currentTarget=SimpleNamespace(value=xml),
    ))
    return output.text


class AhkGenerationTests(unittest.TestCase):
    def test_default_hotkey_opens_the_expected_url(self) -> None:
        xml = '''<xml><block type="hotkey_execute"><value name="NAME">
          <block type="function_key"><field name="function_key">Ctrl</field>
            <value><block type="function_key"><field>Shift</field>
              <value><block type="normal_key"><field>A</field></block></value>
            </block></value>
          </block></value><statement name="DO"><block type="open">
            <value name="NAME"><block type="webpage">
              <field name="NAME">https://www.autohotkey.com/</field>
            </block></value>
          </block></statement></block></xml>'''
        self.assertEqual(compile_xml(xml), '^+A::Run % "https://www.autohotkey.com/"\n\n\n')

    def test_left_alt_modifier_is_kept_as_plain_text(self) -> None:
        xml = '''<xml><block type="hotkey_execute"><value name="NAME">
          <block type="function_key"><field name="function_key">LAlt</field>
            <value><block type="normal_key"><field>B</field></block></value>
          </block></value><statement name="DO"><block type="reload"/></statement></block></xml>'''
        self.assertTrue(compile_xml(xml).startswith('<!B::Reload'), compile_xml(xml))

    def test_nested_arithmetic_and_variable_names(self) -> None:
        xml = '''<xml><block type="variables_set"><field name="VAR">等待 秒數</field>
          <value name="VALUE"><block type="math_arithmetic"><field name="OP">MULTIPLY</field>
            <value name="A"><block type="math_arithmetic"><field name="OP">ADD</field>
              <value name="A"><block type="math_number"><field name="NUM">2</field></block></value>
              <value name="B"><block type="math_number"><field name="NUM">3</field></block></value>
            </block></value>
            <value name="B"><block type="math_number"><field name="NUM">1000</field></block></value>
          </block></value></block></xml>'''
        self.assertEqual(compile_xml(xml), '等待_秒數 := ((2+3)*1000)\n\n')

    def test_text_comments_and_next_blocks_are_preserved(self) -> None:
        xml = '''<xml><block type="msgbox"><comment>第一行\n第二行</comment>
          <value><block type="text"><field>繁體中文 &amp; "引號" `</field></block></value>
          <next><block type="sleep"><value><block type="math_number">
            <field name="NUM"> 500 </field>
          </block></value></block></next>
        </block></xml>'''
        self.assertEqual(
            compile_xml(xml),
            ';第一行\n;第二行\nMsgbox % "繁體中文 & ""引號"" ``"\nSleep % 500\n\n',
        )

    def test_loop_indents_actions_and_reuses_its_counter(self) -> None:
        xml = '''<xml><block type="controls_repeat_ext">
          <value name="TIMES"><block type="math_number"><field name="NUM">3</field></block></value>
          <statement name="DO"><block type="sleep"><value><block type="math_number">
            <field name="NUM">10</field>
          </block></value></block></statement>
        </block></xml>'''
        self.assertRegex(
            compile_xml(xml),
            r'^loop_time_int_(\d+):=3\nLoop %loop_time_int_\1% \{\n    Sleep % 10\n\}\n\n$',
        )

    def test_shared_preamble_is_emitted_once_without_leaking_to_the_next_script(self) -> None:
        hotkey = '''<block type="hotkey_execute_with_setting">
          <value name="NAME"><block type="normal_key"><field>A</field></block></value>
          <statement name="SETTING"><block type="hotkey_execute_setting_ifwinactive">
            <field name="text">記事本</field>
          </block></statement>
          <statement name="DO"><block type="reload"/></statement>
        </block>'''
        namespace = load_functions('templates/ahkblockly.py', {
            'FindCurrent', 'XmlToAHK', 'ToFullWidthString', 'Comment',
            'AHK_value', 'AHK_statement', 'AHK_block',
        })
        output = SimpleNamespace(text='')
        namespace.update(DIV=XmlNode, doc={'textarea_ahk': output})
        for xml in (f'<xml>{hotkey}{hotkey}</xml>', '<xml/>'):
            namespace['XmlToAHK'](SimpleNamespace(
                type='input', currentTarget=SimpleNamespace(value=xml),
            ))
            if xml == '<xml/>':
                self.assertEqual(output.text, '')
            else:
                self.assertEqual(output.text.count('SetTitleMatchMode, 2\n'), 1)
                self.assertEqual(output.text.count('#IfWinActive, 記事本\nA::Reload\n#If\n'), 2)

    def test_empty_disabled_and_unconnected_value_blocks_do_not_emit_code(self) -> None:
        for xml in ('<xml/>', '''<xml>
          <block type="msgbox" disabled="true"><value><block type="text">
            <field>不應執行</field></block></value></block>
          <block type="text"><field>落單文字</field></block>
        </xml>'''):
            with self.subTest(xml=xml):
                self.assertEqual(compile_xml(xml).strip(), '')
