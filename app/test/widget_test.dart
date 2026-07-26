import 'package:flutter_test/flutter_test.dart';

import 'package:doc_convert_ai/main.dart';

void main() {
  testWidgets('首页可正常渲染', (tester) async {
    await tester.pumpWidget(const DocConvertApp());
    expect(find.text('DocConvert AI'), findsOneWidget); // AppBar 标题
    expect(find.text('PDF 转 Word'), findsOneWidget);
    expect(find.text('Word 转 PDF'), findsOneWidget);
  });
}
